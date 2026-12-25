"""SQLite-backed 24 h idempotency cache for the cell agent."""
from __future__ import annotations

import json
import sqlite3
import time
from typing import Any

CACHE_TTL = 24 * 3600


class IdempotencyCache:
    def __init__(self, path: str = ":memory:") -> None:
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.execute("""CREATE TABLE IF NOT EXISTS responses (
            key TEXT PRIMARY KEY, created_at REAL NOT NULL, status INTEGER NOT NULL,
            body TEXT NOT NULL)""")
        self.db.execute("DELETE FROM responses WHERE created_at < ?", (time.time() - CACHE_TTL,))
        self.db.commit()

    def get(self, key: str) -> tuple[int, dict[str, Any]] | None:
        row = self.db.execute("SELECT created_at, status, body FROM responses WHERE key=?", (key,)).fetchone()
        if not row or time.time() - row[0] >= CACHE_TTL:
            return None
        return row[1], json.loads(row[2])

    def put(self, key: str, status: int, body: dict[str, Any]) -> None:
        self.db.execute("INSERT OR REPLACE INTO responses (key, created_at, status, body) VALUES (?,?,?,?)",
                        (key, time.time(), status, json.dumps(body, sort_keys=True)))
        self.db.commit()
