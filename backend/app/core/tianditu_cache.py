"""Opt-in, bounded shared HTTP cache for the operator's authorized TianDiTu service.

Never prefetch tiles, serve expired entries, expose the upstream key, or cache
error responses. The operator must have permission for public shared caching.
"""
from collections import deque
from contextlib import closing
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from io import BytesIO
from email.utils import parsedate_to_datetime
from pathlib import Path
from threading import BoundedSemaphore, Lock
from time import time, monotonic
import os
import logging
import re
import sqlite3
import struct

import httpx
from PIL import Image

from .official_maps import review_number


MAX_TILE_BYTES = 1024 * 1024
MAX_TTL = 432000
MAX_BOUNDARY_ZOOM = 8
MAX_LABEL_ZOOM = 4
CACHE_BYTES = 256 * 1024 * 1024
MAX_DAILY_MISSES = 9000
MAX_MINUTE_MISSES = 120


def server_cache_config():
    if os.getenv("GEOLENS_TIANDITU_SERVER_CACHE") != "1":
        return None
    key = os.getenv("GEOLENS_TIANDITU_SERVER_KEY", "").strip()
    review = review_number(os.getenv("GEOLENS_TIANDITU_REVIEW_NUMBER"))
    if not review or not re.fullmatch(r"[A-Za-z0-9_-]{16,128}", key):
        return None
    return key, review


def valid_tile(layer, z, x, y):
    return layer in {"ibo", "cia"} and 0 <= z <= (MAX_BOUNDARY_ZOOM if layer=="ibo" else MAX_LABEL_ZOOM) and 0 <= x < (1 << z) and 0 <= y < (1 << z)


def ttl(headers):
    # Explicit public freshness only; a private/no-store/no-cache response
    # must not be kept in a shared cache even if max-age is also present.
    directives = {}
    for part in headers.get("cache-control", "").lower().split(","):
        k, _, v = part.strip().partition("=")
        directives[k] = v.strip('"')
    if any(k in directives for k in ("private", "no-store", "no-cache")):
        return 0
    varies={v.strip().lower() for v in headers.get("vary", "").split(",") if v.strip()}
    if headers.get("set-cookie") or not varies.issubset({"accept-encoding","origin","accept"}):
        return 0
    try:
        age = max(0, int(headers.get("age", "0")))
        if headers.get("date"):
            age=max(age,int(time()-parsedate_to_datetime(headers["date"]).timestamp()))
        return max(0, min(MAX_TTL, int(directives.get("s-maxage", directives.get("max-age", "0"))) - age))
    except (ValueError, TypeError, OverflowError):
        return 0


class TileError(Exception):
    def __init__(self, status, reason="tile_unavailable"):
        self.status = status
        self.reason = reason


class TileCache:
    def __init__(self, path: Path):
        self.path = path
        self._init_lock = Lock()
        self._ready = False
        self._stripes = [Lock() for _ in range(64)]
        self._rate_lock = Lock()
        self._recent = deque()
        self._slots = BoundedSemaphore(6)
        # HTTPX INFO messages include complete request URLs; the upstream key
        # must never be printed by the tile-fetching service.
        logging.getLogger("httpx").setLevel(logging.WARNING)
        logging.getLogger("httpcore").setLevel(logging.WARNING)
        self.client = httpx.Client(timeout=httpx.Timeout(10, connect=5), follow_redirects=False,
                                   limits=httpx.Limits(max_connections=6, max_keepalive_connections=6),
                                   trust_env=False)

    def close(self):
        self.client.close()

    def _connect(self):
        with self._init_lock:
            if not self._ready:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                with closing(sqlite3.connect(self.path, timeout=8)) as db, db:
                    db.execute("PRAGMA auto_vacuum=FULL")
                    db.execute("CREATE TABLE IF NOT EXISTS tiles (id TEXT PRIMARY KEY, data BLOB NOT NULL, expires REAL NOT NULL, touched REAL NOT NULL)")
                    db.execute("CREATE INDEX IF NOT EXISTS tile_expiry ON tiles(expires)")
                    db.execute("CREATE INDEX IF NOT EXISTS tile_touch ON tiles(touched)")
                    db.execute("CREATE TABLE IF NOT EXISTS usage (day TEXT PRIMARY KEY, count INTEGER NOT NULL)")
                    db.execute("CREATE TABLE IF NOT EXISTS stats (id INTEGER PRIMARY KEY CHECK(id=1), bytes INTEGER NOT NULL)")
                    db.execute("INSERT OR IGNORE INTO stats VALUES(1,(SELECT COALESCE(SUM(length(data)),0) FROM tiles))")
                    db.execute("CREATE TRIGGER IF NOT EXISTS cache_add AFTER INSERT ON tiles BEGIN UPDATE stats SET bytes=bytes+length(NEW.data) WHERE id=1; END")
                    db.execute("CREATE TRIGGER IF NOT EXISTS cache_remove AFTER DELETE ON tiles BEGIN UPDATE stats SET bytes=bytes-length(OLD.data) WHERE id=1; END")
                self._ready = True
        return sqlite3.connect(self.path, timeout=8)

    def _fresh(self, tile_id, now):
        with closing(self._connect()) as db, db:
            row = db.execute("SELECT data,expires FROM tiles WHERE id=? AND expires>?", (tile_id, now)).fetchone()
            if row:
                db.execute("UPDATE tiles SET touched=? WHERE id=?", (now, tile_id))
                return row[0], max(0, int(row[1] - now)), "HIT"

    def _reserve(self):
        day = datetime.now(timezone(timedelta(hours=8))).date().isoformat()
        with self._rate_lock:
            now = monotonic()
            while self._recent and self._recent[0] <= now - 60:
                self._recent.popleft()
            if len(self._recent) >= MAX_MINUTE_MISSES:
                raise TileError(429,"tile_local_minute_limit")
            with closing(self._connect()) as db, db:
                db.execute("BEGIN IMMEDIATE")
                row = db.execute("SELECT count FROM usage WHERE day=?", (day,)).fetchone()
                if row and row[0] >= MAX_DAILY_MISSES:
                    raise TileError(429,"tile_local_daily_limit")
                db.execute("INSERT INTO usage VALUES (?,1) ON CONFLICT(day) DO UPDATE SET count=count+1", (day,))
                db.execute("DELETE FROM usage WHERE day<?", ((datetime.now(timezone(timedelta(hours=8))).date() - timedelta(days=7)).isoformat(),))
            self._recent.append(now)

    def _fetch(self, key, layer, z, x, y):
        params = dict(SERVICE="WMTS", REQUEST="GetTile", VERSION="1.0.0", LAYER=layer, STYLE="default",
                      TILEMATRIXSET="w", FORMAT="tiles", TILEMATRIX=z, TILEROW=y, TILECOL=x, tk=key)
        try:
            with self.client.stream("GET", f"https://t0.tianditu.gov.cn/{layer}_w/wmts", params=params) as r:
                if r.status_code != 200:
                    raise TileError(429,"tile_upstream_rate_limit") if r.status_code == 429 else TileError(502)
                if r.headers.get("content-type", "").split(";")[0].strip().lower() != "image/png":
                    raise TileError(502)
                data = bytearray()
                for chunk in r.iter_bytes():
                    data.extend(chunk)
                    if len(data) > MAX_TILE_BYTES:
                        raise TileError(502)
                if len(data) < 33 or data[:8] != b"\x89PNG\r\n\x1a\n" or data[12:16] != b"IHDR" or struct.unpack(">II", data[16:24]) != (256, 256):
                    raise TileError(502)
                try:
                    with Image.open(BytesIO(data)) as bitmap:
                        bitmap.verify()
                except (OSError, ValueError, SyntaxError):
                    raise TileError(502) from None
                return bytes(data), ttl(r.headers)
        except httpx.HTTPError:
            # Do not propagate exception text, which may include the upstream URL/key.
            raise TileError(502) from None

    def _store(self, tile_id, data, fresh_for, now):
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("DELETE FROM tiles WHERE expires<=? OR id=?", (now, tile_id))
            size = db.execute("SELECT bytes FROM stats WHERE id=1").fetchone()[0]
            while size + len(data) > CACHE_BYTES:
                old = db.execute("SELECT id,length(data) FROM tiles ORDER BY touched LIMIT 128").fetchall()
                if not old:
                    break
                db.executemany("DELETE FROM tiles WHERE id=?", ((i,) for i, _ in old))
                size -= sum(n for _, n in old)
            if size + len(data) <= CACHE_BYTES:
                db.execute("INSERT INTO tiles VALUES(?,?,?,?)", (tile_id, data, now + fresh_for, now))

    def get(self, key, review, layer, z, x, y):
        if not valid_tile(layer, z, x, y):
            raise TileError(404)
        # Different source reviews never share stale map material.
        tile_id = f"{sha256(review.encode()).hexdigest()[:24]}:{layer}:{z}:{x}:{y}"
        with self._stripes[hash(tile_id) % len(self._stripes)]:
            found = self._fresh(tile_id, time())
            if found:
                return found
            if not self._slots.acquire(timeout=2):
                raise TileError(503)
            try:
                self._reserve()
                data, fresh_for = self._fetch(key, layer, z, x, y)
                if fresh_for:
                    self._store(tile_id, data, fresh_for, time())
                return data, fresh_for, "MISS"
            finally:
                self._slots.release()
