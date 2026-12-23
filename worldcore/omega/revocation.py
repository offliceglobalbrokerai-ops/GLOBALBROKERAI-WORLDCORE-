"""SQLite-backed capability revocation registry."""
from __future__ import annotations

import sqlite3
import threading
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path


class RevocationRegistry:
    def __init__(self, database: str | Path) -> None:
        self.database = str(database)
        self._lock = threading.RLock()
        with closing(self._connect()) as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS revoked_capabilities (
                    capability_id TEXT PRIMARY KEY,
                    revoked_at TEXT NOT NULL,
                    reason TEXT NOT NULL
                )
                """
            )
            integrity = connection.execute("PRAGMA quick_check").fetchall()
            if integrity != [("ok",)]:
                raise sqlite3.DatabaseError(
                    "revocation database integrity check failed"
                )

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(
            self.database, timeout=10, isolation_level=None
        )
        connection.execute("PRAGMA busy_timeout=10000")
        connection.execute("PRAGMA synchronous=FULL")
        return connection

    def revoke(self, capability_id: str, reason: str) -> None:
        if not capability_id.strip() or not reason.strip():
            raise ValueError("capability id and revocation reason are required")
        with self._lock, closing(self._connect()) as connection:
            connection.execute(
                "INSERT OR IGNORE INTO revoked_capabilities(capability_id, revoked_at, reason) VALUES (?, ?, ?)",
                (capability_id, datetime.now(timezone.utc).isoformat(), reason),
            )

    def is_revoked(self, capability_id: str) -> bool:
        with self._lock, closing(self._connect()) as connection:
            row = connection.execute(
                "SELECT 1 FROM revoked_capabilities WHERE capability_id = ?", (capability_id,)
            ).fetchone()
            return row is not None
