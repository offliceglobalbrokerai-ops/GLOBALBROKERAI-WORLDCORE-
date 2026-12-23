"""Append-only, hash-chained security audit journal backed by SQLite."""
from __future__ import annotations
import hashlib
import hmac
import json
import math
import sqlite3
import time
from pathlib import Path
from typing import Any
from uuid import uuid4

GENESIS_HASH = "0" * 64

def _canonical(value: dict[str, Any]) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)

class SecurityAuditJournal:
    """Local append-only journal; tamper-evident, not a signed external archive."""
    def __init__(self, database_path: str | Path = "data/worldcore.db") -> None:
        self.database_path = str(database_path)
        self._memory_uri = None
        self._anchor = None
        if self.database_path == ":memory:":
            self._memory_uri = f"file:worldcore_audit_{uuid4().hex}?mode=memory&cache=shared"
            self._anchor = sqlite3.connect(
                self._memory_uri, uri=True, timeout=10, check_same_thread=False
            )
        else:
            Path(self.database_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS security_audit_events (
                    sequence INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_id TEXT NOT NULL UNIQUE,
                    occurred_at REAL NOT NULL,
                    event_type TEXT NOT NULL,
                    actor_id TEXT,
                    resource TEXT NOT NULL,
                    outcome TEXT NOT NULL,
                    request_id TEXT,
                    details_json TEXT NOT NULL,
                    previous_hash TEXT NOT NULL,
                    event_hash TEXT NOT NULL UNIQUE
                );
                CREATE TRIGGER IF NOT EXISTS security_audit_no_update
                BEFORE UPDATE ON security_audit_events
                BEGIN SELECT RAISE(ABORT, 'audit journal is append-only'); END;
                CREATE TRIGGER IF NOT EXISTS security_audit_no_delete
                BEFORE DELETE ON security_audit_events
                BEGIN SELECT RAISE(ABORT, 'audit journal is append-only'); END;
            """)

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(
            self._memory_uri, uri=True, timeout=10
        ) if self._memory_uri else sqlite3.connect(self.database_path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA busy_timeout = 10000")
        return db

    @staticmethod
    def _event_hash(payload: dict[str, Any]) -> str:
        return hashlib.sha256(_canonical(payload).encode("utf-8")).hexdigest()

    def append(self, *, event_type: str, resource: str, outcome: str,
               actor_id: str | None = None, request_id: str | None = None,
               details: dict[str, Any] | None = None,
               occurred_at: float | None = None) -> dict[str, Any]:
        for name, value in (
            ("event_type", event_type), ("resource", resource), ("outcome", outcome)
        ):
            if not isinstance(value, str) or not value.strip() or len(value) > 160:
                raise ValueError(f"{name} must be a non-empty string of at most 160 characters")
        if actor_id is not None and (not isinstance(actor_id, str) or len(actor_id) > 200):
            raise ValueError("actor_id must be at most 200 characters")
        if request_id is not None and (not isinstance(request_id, str) or len(request_id) > 64):
            raise ValueError("request_id must be at most 64 characters")
        if details is not None and not isinstance(details, dict):
            raise ValueError("details must be an object")
        details_json = _canonical(details or {})
        if len(details_json) > 4096:
            raise ValueError("details exceed 4096 encoded characters")
        timestamp = time.time() if occurred_at is None else float(occurred_at)
        if not math.isfinite(timestamp) or timestamp < 0:
            raise ValueError("occurred_at must be a finite non-negative timestamp")
        event_id = str(uuid4())
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            previous = db.execute(
                "SELECT event_hash FROM security_audit_events ORDER BY sequence DESC LIMIT 1"
            ).fetchone()
            previous_hash = previous["event_hash"] if previous else GENESIS_HASH
            payload = {
                "event_id": event_id, "occurred_at": timestamp, "event_type": event_type,
                "actor_id": actor_id, "resource": resource, "outcome": outcome,
                "request_id": request_id, "details_json": details_json,
                "previous_hash": previous_hash,
            }
            event_hash = self._event_hash(payload)
            db.execute("""INSERT INTO security_audit_events
                (event_id, occurred_at, event_type, actor_id, resource, outcome,
                 request_id, details_json, previous_hash, event_hash)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (event_id, timestamp, event_type, actor_id, resource, outcome,
                 request_id, details_json, previous_hash, event_hash))
        return {**payload, "event_hash": event_hash}

    def verify(self) -> dict[str, Any]:
        previous_hash = GENESIS_HASH
        checked = 0
        with self._connect() as db:
            rows = db.execute(
                "SELECT * FROM security_audit_events ORDER BY sequence ASC"
            ).fetchall()
        for row in rows:
            payload = {
                "event_id": row["event_id"], "occurred_at": row["occurred_at"],
                "event_type": row["event_type"], "actor_id": row["actor_id"],
                "resource": row["resource"], "outcome": row["outcome"],
                "request_id": row["request_id"], "details_json": row["details_json"],
                "previous_hash": row["previous_hash"],
            }
            if row["previous_hash"] != previous_hash or not hmac.compare_digest(
                self._event_hash(payload), row["event_hash"]
            ):
                return {"valid": False, "checked": checked, "broken_sequence": row["sequence"]}
            previous_hash = row["event_hash"]
            checked += 1
        return {"valid": True, "checked": checked, "head_hash": previous_hash}
