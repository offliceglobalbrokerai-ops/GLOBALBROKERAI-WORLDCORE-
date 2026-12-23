"""Tamper-evident, payload-free security decision journal."""
from __future__ import annotations

import hashlib
import json
import sqlite3
import time
from pathlib import Path
from typing import Any


_GENESIS = "0" * 64


class SecurityAuditStore:
    """Append-only-by-contract SQLite journal with a verifiable hash chain.

    The chain detects edits/deletions when verified, but a privileged database
    operator can rewrite the entire chain. Use external immutable storage for
    independently tamper-proof retention.
    """

    def __init__(self, path: str | Path):
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        with self.db() as connection:
            connection.executescript("""
                CREATE TABLE IF NOT EXISTS security_audit_events (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    occurred_at INTEGER NOT NULL,
                    actor_id TEXT NOT NULL,
                    tenant_id TEXT NOT NULL,
                    module_id TEXT NOT NULL,
                    plugin_id TEXT NOT NULL,
                    execution_id TEXT,
                    action TEXT NOT NULL,
                    outcome TEXT NOT NULL CHECK(outcome IN ('allow','deny')),
                    reason_code TEXT NOT NULL,
                    previous_hash TEXT NOT NULL,
                    event_hash TEXT NOT NULL UNIQUE
                );
                CREATE INDEX IF NOT EXISTS idx_security_audit_scope
                  ON security_audit_events(tenant_id,event_id DESC);
            """)

    def db(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=10)
        connection.row_factory = sqlite3.Row
        return connection

    @staticmethod
    def _canonical(event: dict[str, Any]) -> str:
        return json.dumps(event, sort_keys=True, separators=(",", ":"), ensure_ascii=True)

    def record(
        self, *, actor_id: str, tenant_id: str, module_id: str,
        plugin_id: str, action: str, outcome: str, reason_code: str,
        execution_id: str | None = None,
    ) -> int:
        values = {
            "actor_id": actor_id, "tenant_id": tenant_id, "module_id": module_id,
            "plugin_id": plugin_id, "action": action, "outcome": outcome,
            "reason_code": reason_code, "execution_id": execution_id,
        }
        for key, value in values.items():
            if value is not None and (
                not isinstance(value, str) or not value.strip() or len(value) > 256
            ):
                raise ValueError(f"{key} must be a non-empty bounded string")
        if outcome not in {"allow", "deny"}:
            raise ValueError("outcome must be allow or deny")
        occurred_at = int(time.time())
        with self.db() as connection:
            connection.execute("BEGIN IMMEDIATE")
            previous = connection.execute(
                "SELECT event_hash FROM security_audit_events ORDER BY event_id DESC LIMIT 1"
            ).fetchone()
            previous_hash = previous["event_hash"] if previous else _GENESIS
            body = {"occurred_at": occurred_at, **values, "previous_hash": previous_hash}
            event_hash = hashlib.sha256(self._canonical(body).encode("utf-8")).hexdigest()
            cursor = connection.execute(
                """INSERT INTO security_audit_events
                   (occurred_at,actor_id,tenant_id,module_id,plugin_id,execution_id,
                    action,outcome,reason_code,previous_hash,event_hash)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                (occurred_at, actor_id, tenant_id, module_id, plugin_id, execution_id,
                 action, outcome, reason_code, previous_hash, event_hash),
            )
            return int(cursor.lastrowid)

    def verify_chain(self) -> dict[str, Any]:
        with self.db() as connection:
            rows = connection.execute(
                "SELECT * FROM security_audit_events ORDER BY event_id"
            ).fetchall()
        previous_hash = _GENESIS
        for row in rows:
            body = {
                "occurred_at": row["occurred_at"], "actor_id": row["actor_id"],
                "tenant_id": row["tenant_id"], "module_id": row["module_id"],
                "plugin_id": row["plugin_id"], "action": row["action"],
                "outcome": row["outcome"], "reason_code": row["reason_code"],
                "execution_id": row["execution_id"], "previous_hash": previous_hash,
            }
            expected = hashlib.sha256(self._canonical(body).encode("utf-8")).hexdigest()
            if row["previous_hash"] != previous_hash or row["event_hash"] != expected:
                return {"valid": False, "checked": int(row["event_id"]), "events": len(rows)}
            previous_hash = row["event_hash"]
        return {"valid": True, "checked": len(rows), "events": len(rows)}

    def list_events(
        self, *, tenant_id: str | None = None, limit: int = 100
    ) -> list[dict[str, Any]]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 1000:
            raise ValueError("limit must be between 1 and 1000")
        with self.db() as connection:
            if tenant_id is None:
                rows = connection.execute(
                    "SELECT * FROM security_audit_events ORDER BY event_id DESC LIMIT ?",
                    (limit,),
                ).fetchall()
            else:
                rows = connection.execute(
                    """SELECT * FROM security_audit_events WHERE tenant_id=?
                       ORDER BY event_id DESC LIMIT ?""",
                    (tenant_id, limit),
                ).fetchall()
        return [dict(row) for row in rows]
