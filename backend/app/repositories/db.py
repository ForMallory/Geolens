import sqlite3
from contextlib import contextmanager
from typing import Iterator
from ..core.config import Settings
from ..models.game import SCHEMA

def connect(settings: Settings) -> sqlite3.Connection:
    settings.storage.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(settings.db_path, timeout=8, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=8000")
    return conn

def init_db(settings: Settings):
    with connection(settings) as conn:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.executescript(SCHEMA)
        # Existing sessions were calculated under the old scoring convention.
        # Mark them legacy rather than mixing incomparable scores in the new ranking.
        conn.execute("BEGIN IMMEDIATE")
        try:
            if not any(row["name"] == "score_version" for row in conn.execute("PRAGMA table_info(game_sessions)")):
                conn.execute("ALTER TABLE game_sessions ADD COLUMN score_version INTEGER NOT NULL DEFAULT 1")
            conn.commit()
        except BaseException:
            conn.rollback()
            raise

@contextmanager
def connection(settings: Settings) -> Iterator[sqlite3.Connection]:
    conn = connect(settings)
    try:
        yield conn
    finally:
        conn.close()

@contextmanager
def transaction(settings: Settings) -> Iterator[sqlite3.Connection]:
    with connection(settings) as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            yield conn
        except BaseException:
            conn.rollback()
            raise
        else:
            conn.commit()
