"""Append-only, tenant-scoped evidence ledger for AI Orchestrator execution."""
from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock
from uuid import uuid4
from typing import Any


_GENESIS = "0" * 64


class CoordinationEvidenceStore:
    """Hash-chained evidence records; no update/delete API is exposed."""

    def __init__(self, database_path: str | Path) -> None:
        self.database_path = str(database_path)
        self._lock = RLock()
        self._uri = False
        self._dsn = self.database_path
        self._anchor = None
        if self.database_path == ":memory:":
            self._dsn = f"file:ai_orchestrator_evidence_{uuid4().hex}?mode=memory&cache=shared"
            self._uri = True
            self._anchor = sqlite3.connect(self._dsn, uri=True, timeout=10)
        else:
            Path(self.database_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        with self._lock, self._connect() as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS ai_orchestrator_evidence (
                    evidence_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    tenant_id TEXT NOT NULL,
                    subfunction_id TEXT NOT NULL,
                    action TEXT NOT NULL,
                    outcome TEXT NOT NULL CHECK(outcome IN ('started', 'succeeded', 'failed')),
                    result_digest TEXT,
                    error_type TEXT,
                    previous_hash TEXT NOT NULL,
                    event_hash TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
            """)
            schema = connection.execute(
                "SELECT sql FROM sqlite_master "
                "WHERE type='table' AND name='ai_orchestrator_evidence'"
            ).fetchone()
            if schema is not None and "'started'" not in str(schema["sql"]):
                # Rebuild the table so databases created by the earlier two-state
                # ledger can accept the new started/succeeded/failed lifecycle.
                connection.execute("BEGIN IMMEDIATE")
                connection.execute("DROP TRIGGER IF EXISTS ai_orchestrator_evidence_no_update")
                connection.execute("DROP TRIGGER IF EXISTS ai_orchestrator_evidence_no_delete")
                connection.execute("DROP INDEX IF EXISTS idx_ai_orchestrator_evidence_tenant")
                connection.execute("""
                    CREATE TABLE ai_orchestrator_evidence_new (
                        evidence_id INTEGER PRIMARY KEY AUTOINCREMENT,
                        tenant_id TEXT NOT NULL,
                        subfunction_id TEXT NOT NULL,
                        action TEXT NOT NULL,
                        outcome TEXT NOT NULL CHECK(outcome IN ('started', 'succeeded', 'failed')),
                        result_digest TEXT,
                        error_type TEXT,
                        previous_hash TEXT NOT NULL,
                        event_hash TEXT NOT NULL,
                        created_at TEXT NOT NULL
                    )
                """)
                connection.execute("""
                    INSERT INTO ai_orchestrator_evidence_new
                    SELECT evidence_id, tenant_id, subfunction_id, action, outcome,
                           result_digest, error_type, previous_hash, event_hash, created_at
                    FROM ai_orchestrator_evidence ORDER BY evidence_id
                """)
                connection.execute("DROP TABLE ai_orchestrator_evidence")
                connection.execute(
                    "ALTER TABLE ai_orchestrator_evidence_new RENAME TO ai_orchestrator_evidence"
                )
            connection.execute("""
                CREATE INDEX IF NOT EXISTS idx_ai_orchestrator_evidence_tenant
                ON ai_orchestrator_evidence(tenant_id, evidence_id DESC)
            """)
            connection.execute("""
                CREATE TRIGGER IF NOT EXISTS ai_orchestrator_evidence_no_update
                BEFORE UPDATE ON ai_orchestrator_evidence
                BEGIN SELECT RAISE(ABORT, 'AI Orchestrator evidence is append-only'); END
            """)
            connection.execute("""
                CREATE TRIGGER IF NOT EXISTS ai_orchestrator_evidence_no_delete
                BEFORE DELETE ON ai_orchestrator_evidence
                BEGIN SELECT RAISE(ABORT, 'AI Orchestrator evidence is append-only'); END
            """)

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self._dsn, timeout=10, uri=self._uri)
        connection.row_factory = sqlite3.Row
        return connection

    @staticmethod
    def _canonical(event: dict[str, Any]) -> str:
        return json.dumps(event, ensure_ascii=False, sort_keys=True, separators=(",", ":"))

    def append(
        self,
        *,
        tenant_id: str,
        subfunction_id: str,
        action: str,
        outcome: str,
        result_digest: str | None = None,
        error_type: str | None = None,
    ) -> dict[str, Any]:
        if not isinstance(tenant_id, str) or not tenant_id.strip() or len(tenant_id) > 128:
            raise ValueError("tenant_id must contain 1 to 128 characters")
        if not isinstance(subfunction_id, str) or not subfunction_id.strip():
            raise ValueError("subfunction_id is required")
        if not isinstance(action, str) or not action.strip():
            raise ValueError("action is required")
        if outcome not in {"started", "succeeded", "failed"}:
            raise ValueError("outcome must be started, succeeded or failed")
        created_at = datetime.now(timezone.utc).isoformat(timespec="microseconds")
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            last = connection.execute(
                "SELECT event_hash FROM ai_orchestrator_evidence ORDER BY evidence_id DESC LIMIT 1"
            ).fetchone()
            previous_hash = last["event_hash"] if last else _GENESIS
            next_id_row = connection.execute(
                "SELECT COALESCE(MAX(evidence_id), 0) + 1 AS next_id FROM ai_orchestrator_evidence"
            ).fetchone()
            evidence_id = int(next_id_row["next_id"])
            event = {
                "evidence_id": evidence_id,
                "tenant_id": tenant_id.strip(),
                "subfunction_id": subfunction_id,
                "action": action,
                "outcome": outcome,
                "result_digest": result_digest,
                "error_type": error_type,
                "previous_hash": previous_hash,
                "created_at": created_at,
            }
            event_hash = hashlib.sha256(self._canonical(event).encode("utf-8")).hexdigest()
            connection.execute(
                """INSERT INTO ai_orchestrator_evidence
                   (evidence_id, tenant_id, subfunction_id, action, outcome,
                    result_digest, error_type, previous_hash, event_hash, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (evidence_id, tenant_id.strip(), subfunction_id, action, outcome,
                 result_digest, error_type, previous_hash, event_hash, created_at),
            )
        return {**event, "event_hash": event_hash}

    def list(self, *, tenant_id: str, limit: int = 100) -> list[dict[str, Any]]:
        if not isinstance(tenant_id, str) or not tenant_id.strip():
            raise ValueError("tenant_id is required")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise ValueError("limit must be an integer between 1 and 500")
        with self._lock, self._connect() as connection:
            rows = connection.execute(
                """SELECT evidence_id, tenant_id, subfunction_id, action, outcome,
                          result_digest, error_type, previous_hash, event_hash, created_at
                   FROM ai_orchestrator_evidence
                   WHERE tenant_id=? ORDER BY evidence_id DESC LIMIT ?""",
                (tenant_id.strip(), limit),
            ).fetchall()
        return [dict(row) for row in rows]

    def verify(self) -> dict[str, Any]:
        with self._lock, self._connect() as connection:
            rows = connection.execute(
                """SELECT evidence_id, tenant_id, subfunction_id, action, outcome,
                          result_digest, error_type, previous_hash, event_hash, created_at
                   FROM ai_orchestrator_evidence ORDER BY evidence_id"""
            ).fetchall()
        previous_hash = _GENESIS
        checked = 0
        for row in rows:
            event = dict(row)
            recorded_hash = event.pop("event_hash")
            if event["previous_hash"] != previous_hash:
                return {
                    "valid": False,
                    "checked_entries": checked,
                    "broken_at": event["evidence_id"],
                }
            expected_hash = hashlib.sha256(self._canonical(event).encode("utf-8")).hexdigest()
            if recorded_hash != expected_hash:
                return {
                    "valid": False,
                    "checked_entries": checked,
                    "broken_at": event["evidence_id"],
                }
            previous_hash = recorded_hash
            checked += 1
        return {"valid": True, "checked_entries": checked, "head_hash": previous_hash}
