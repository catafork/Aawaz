"""SQLite connection, transaction savepoints, and JSON column helpers."""

from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator, TypeVar

from backend.config import config
from .schema import SCHEMA_SQL, SCHEMA_VERSION

T = TypeVar("T")

_lock = threading.RLock()
_db: sqlite3.Connection | None = None
_tx_depth = 0


def get_db() -> sqlite3.Connection:
    global _db
    with _lock:
        if _db is not None:
            return _db
        target = config.database_path
        if target != ":memory:":
            Path(target).parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(target, check_same_thread=False, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA busy_timeout = 5000;")
        conn.executescript(SCHEMA_SQL)
        user_cols = {row[1] for row in conn.execute("PRAGMA table_info(users)").fetchall()}
        if "password_hash" not in user_cols:
            conn.execute("ALTER TABLE users ADD COLUMN password_hash TEXT")
        if "username" not in user_cols:
            conn.execute("ALTER TABLE users ADD COLUMN username TEXT")
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_users_username ON users(username)")
        conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION};")
        _db = conn
        return _db


def close_db() -> None:
    global _db, _tx_depth
    with _lock:
        if _db is not None:
            _db.close()
            _db = None
            _tx_depth = 0


@contextmanager
def with_transaction() -> Iterator[sqlite3.Connection]:
    """Run block inside a transaction (nested calls use savepoints)."""
    global _tx_depth
    with _lock:
        conn = get_db()
        depth = _tx_depth
        savepoint = f"sp_{depth}"
        conn.execute("BEGIN IMMEDIATE" if depth == 0 else f"SAVEPOINT {savepoint}")
        _tx_depth += 1
        try:
            yield conn
            conn.execute("COMMIT" if depth == 0 else f"RELEASE {savepoint}")
        except BaseException:
            try:
                if depth == 0:
                    conn.execute("ROLLBACK")
                else:
                    conn.execute(f"ROLLBACK TO {savepoint}")
                    conn.execute(f"RELEASE {savepoint}")
            except sqlite3.Error:
                pass
            raise
        finally:
            _tx_depth = depth


def parse_json_column(value: Any, fallback: T) -> T:
    if not isinstance(value, str) or not value:
        return fallback
    try:
        return json.loads(value)
    except Exception:
        return fallback


def is_unique_violation(err: BaseException) -> bool:
    return isinstance(err, sqlite3.IntegrityError) and "UNIQUE constraint failed" in str(err)
