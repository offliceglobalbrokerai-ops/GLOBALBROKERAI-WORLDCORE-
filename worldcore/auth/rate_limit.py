"""Process-local sliding-window throttling for public authentication entry points."""
from __future__ import annotations

import time
import sqlite3
from collections import defaultdict, deque
from threading import Lock


class AuthRateLimiter:
    """Bounded per-key request window; use a shared gateway for multi-worker deployments."""

    def __init__(
        self, *, limit: int = 10, window_seconds: int = 60, max_keys: int = 10_000
    ) -> None:
        if limit < 1 or window_seconds < 1 or max_keys < 1:
            raise ValueError("Rate limit, window and max_keys must be positive")
        self.limit = limit
        self.window_seconds = window_seconds
        self.max_keys = max_keys
        self._events: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def allow(self, key: str, *, now: float | None = None) -> bool:
        if not isinstance(key, str) or not key.strip():
            return False
        current = time.monotonic() if now is None else now
        with self._lock:
            events = self._events.get(key)
            if events is None:
                if len(self._events) >= self.max_keys:
                    cutoff = current - self.window_seconds
                    stale = [
                        name for name, items in self._events.items()
                        if not items or items[-1] <= cutoff
                    ]
                    for name in stale:
                        self._events.pop(name, None)
                    # Fail closed instead of growing memory without bound under
                    # high-cardinality or spoofed client identifiers.
                    if len(self._events) >= self.max_keys:
                        return False
                events = self._events[key]
            while events and events[0] <= current - self.window_seconds:
                events.popleft()
            if len(events) >= self.limit:
                return False
            events.append(current)
            return True



class SQLiteAuthRateLimiter:
    """Atomic SQLite-backed sliding-window limiter shared by app workers.

    Keys are fingerprinted before persistence. If the backing store is unavailable
    or its bounded event table is full, requests are denied (fail closed).
    """

    def __init__(
        self,
        database_path: str,
        *,
        limit: int = 10,
        window_seconds: int = 60,
        max_events: int = 100_000,
    ) -> None:
        import sqlite3
        from pathlib import Path
        from uuid import uuid4

        if limit < 1 or window_seconds < 1 or max_events < limit:
            raise ValueError(
                "Rate limit, window and max_events must be positive and max_events >= limit"
            )
        self.limit = limit
        self.window_seconds = window_seconds
        self.max_events = max_events
        self.database_path = str(database_path)
        self._memory_uri = (
            f"file:worldcore_auth_rate_{uuid4().hex}?mode=memory&cache=shared"
            if self.database_path == ":memory:" else None
        )
        self._memory_anchor = (
            sqlite3.connect(self._memory_uri, uri=True, timeout=10, check_same_thread=False)
            if self._memory_uri else None
        )
        if self.database_path != ":memory:":
            Path(self.database_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS auth_rate_limit_events (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    key_hash TEXT NOT NULL,
                    occurred_at REAL NOT NULL
                )
            """)
            db.execute(
                "CREATE INDEX IF NOT EXISTS idx_auth_rate_events_key_time "
                "ON auth_rate_limit_events(key_hash, occurred_at)"
            )
            db.execute(
                "CREATE INDEX IF NOT EXISTS idx_auth_rate_events_time "
                "ON auth_rate_limit_events(occurred_at)"
            )

    def _connect(self):
        import sqlite3

        db = (
            sqlite3.connect(self._memory_uri, uri=True, timeout=10)
            if self._memory_uri else sqlite3.connect(self.database_path, timeout=10)
        )
        db.execute("PRAGMA busy_timeout = 10000")
        return db

    @staticmethod
    def _fingerprint(key: str) -> str:
        import hashlib

        if not isinstance(key, str) or not key or len(key) > 1024:
            raise ValueError("Rate-limit key must be a non-empty string of at most 1024 characters")
        return hashlib.sha256(key.encode("utf-8")).hexdigest()

    def allow(self, key: str, *, now: float | None = None) -> bool:
        return self.allow_many([key], now=now)

    def allow_many(self, keys: list[str], *, now: float | None = None) -> bool:
        import time

        if not isinstance(keys, list) or not keys:
            return False
        try:
            fingerprints = list(dict.fromkeys(self._fingerprint(key) for key in keys))
            current = time.time() if now is None else float(now)
            if current < 0:
                return False
            cutoff = current - self.window_seconds
            with self._connect() as db:
                db.execute("BEGIN IMMEDIATE")
                db.execute("DELETE FROM auth_rate_limit_events WHERE occurred_at <= ?", (cutoff,))
                total = db.execute("SELECT COUNT(*) FROM auth_rate_limit_events").fetchone()[0]
                if total + len(fingerprints) > self.max_events:
                    return False
                for fingerprint in fingerprints:
                    count = db.execute(
                        "SELECT COUNT(*) FROM auth_rate_limit_events "
                        "WHERE key_hash=? AND occurred_at > ?",
                        (fingerprint, cutoff),
                    ).fetchone()[0]
                    if count >= self.limit:
                        return False
                db.executemany(
                    "INSERT INTO auth_rate_limit_events(key_hash, occurred_at) VALUES(?, ?)",
                    [(fingerprint, current) for fingerprint in fingerprints],
                )
                return True
        except (OSError, sqlite3.Error, ValueError, TypeError):
            return False
