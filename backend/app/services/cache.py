"""Lightweight SQLite TTL cache for market comps to preserve API quotas."""

from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path
from typing import Any

from app.config import BACKEND_DIR

DEFAULT_CACHE_DB = BACKEND_DIR / ".comps_cache.db"
DEFAULT_TTL_SECONDS = 6 * 3600  # 6 hours


class CompsCache:
    """Simple SQLite key-value cache with TTL expiration."""

    def __init__(self, db_path: Path | None = None) -> None:
        self.db_path = db_path or DEFAULT_CACHE_DB
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(str(self.db_path))

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS comps_cache (
                    cache_key TEXT PRIMARY KEY,
                    payload_json TEXT NOT NULL,
                    expires_at REAL NOT NULL
                )
                """
            )

    def get(self, cache_key: str) -> dict[str, Any] | None:
        now = time.time()
        with self._connect() as conn:
            row = conn.execute(
                "SELECT payload_json, expires_at FROM comps_cache WHERE cache_key = ?",
                (cache_key,),
            ).fetchone()
            if not row:
                return None
            payload_json, expires_at = row
            if expires_at <= now:
                conn.execute("DELETE FROM comps_cache WHERE cache_key = ?", (cache_key,))
                return None
            try:
                data = json.loads(payload_json)
                return data if isinstance(data, dict) else None
            except json.JSONDecodeError:
                return None

    def set(self, cache_key: str, payload: dict[str, Any], ttl_seconds: int = DEFAULT_TTL_SECONDS) -> None:
        expires_at = time.time() + max(1, ttl_seconds)
        serialized = json.dumps(payload)
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO comps_cache (cache_key, payload_json, expires_at)
                VALUES (?, ?, ?)
                ON CONFLICT(cache_key) DO UPDATE SET
                    payload_json = excluded.payload_json,
                    expires_at = excluded.expires_at
                """,
                (cache_key, serialized, expires_at),
            )

    def clear(self) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM comps_cache")
