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
