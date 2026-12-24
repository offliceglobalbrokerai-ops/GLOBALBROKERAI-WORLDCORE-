"""Persistent evidence and lifecycle control for all OMEGA subfunctions."""
from __future__ import annotations
import json
import sqlite3
from datetime import datetime, timezone
from typing import Any

_ALLOWED_STATES = {"registered", "active", "paused", "disabled", "deprecated", "failed"}
_TRANSITIONS = {
    "registered": {"active", "disabled", "deprecated"},
    "active": {"paused", "disabled", "failed", "deprecated"},
    "paused": {"active", "disabled", "deprecated", "failed"},
    "disabled": {"registered", "active", "deprecated"},
    "failed": {"registered", "active", "disabled", "deprecated"},
    "deprecated": set(),
}

def _now() -> str:
    return datetime.now(timezone.utc).isoformat()

class OmegaSubfunctionEvidenceStore:
    def __init__(self, database_path: str) -> None:
        self.database_path = database_path
        self._memory_connection = None
        with self._connect() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS omega_subfunction_evidence (
                function_id TEXT PRIMARY KEY, parent_function_id TEXT NOT NULL,
                status TEXT NOT NULL, version TEXT NOT NULL, owner TEXT NOT NULL,
                metadata_json TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
            )""")
            db.execute("""CREATE TABLE IF NOT EXISTS omega_subfunction_evidence_events (
                event_id INTEGER PRIMARY KEY AUTOINCREMENT, function_id TEXT NOT NULL,
                from_status TEXT, to_status TEXT NOT NULL, actor TEXT NOT NULL,
                note TEXT NOT NULL, created_at TEXT NOT NULL
            )""")

    def _connect(self):
        if self.database_path == ":memory:":
            if self._memory_connection is None:
                self._memory_connection = sqlite3.connect(":memory:", timeout=10)
                self._memory_connection.row_factory = sqlite3.Row
            return self._memory_connection
        db = sqlite3.connect(self.database_path, timeout=10)
        db.row_factory = sqlite3.Row
        return db

    @staticmethod
    def _decode(row):
        if row is None:
            return None
        item = dict(row)
        item["metadata"] = json.loads(item.pop("metadata_json"))
        return item

    def register(self, item: dict[str, Any], version: str = "1.0.0",
                 owner: str = "omega", metadata: dict[str, Any] | None = None):
        now = _now()
        encoded = json.dumps(metadata or {}, ensure_ascii=False, sort_keys=True, allow_nan=False)
        with self._connect() as db:
            db.execute("""INSERT OR IGNORE INTO omega_subfunction_evidence
                VALUES (?, ?, 'registered', ?, ?, ?, ?, ?)""",
                (item["function_id"], item["parent_function_id"], version, owner, encoded, now, now))
        return self.get(item["function_id"])

    def get(self, function_id: str):
        with self._connect() as db:
            return self._decode(db.execute(
                "SELECT * FROM omega_subfunction_evidence WHERE function_id=?", (function_id,)
            ).fetchone())

    def list(self, parent_function_id: str | None = None, status: str | None = None,
             limit: int = 500):
        if not 1 <= limit <= 1000:
            raise ValueError("limit must be between 1 and 1000")
        if status is not None and status not in _ALLOWED_STATES:
            raise ValueError("unknown subfunction status")
        clauses, args = [], []
        if parent_function_id:
            clauses.append("parent_function_id=?"); args.append(parent_function_id)
        if status:
            clauses.append("status=?"); args.append(status)
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        with self._connect() as db:
            rows = db.execute(
                "SELECT * FROM omega_subfunction_evidence" + where +
                " ORDER BY parent_function_id, function_id LIMIT ?", (*args, limit)
            ).fetchall()
        return [self._decode(row) for row in rows]

    def transition(self, function_id: str, status: str, actor: str = "omega", note: str = ""):
        if status not in _ALLOWED_STATES:
            raise ValueError("unknown subfunction status")
        with self._connect() as db:
            row = db.execute("SELECT status FROM omega_subfunction_evidence WHERE function_id=?",
                             (function_id,)).fetchone()
            if row is None:
                raise KeyError("Subfunction evidence not found")
            previous = row["status"]
            if status not in _TRANSITIONS[previous]:
                raise ValueError(f"Invalid subfunction status transition: {previous} -> {status}")
            now = _now()
            db.execute("UPDATE omega_subfunction_evidence SET status=?, updated_at=? WHERE function_id=?",
                       (status, now, function_id))
            db.execute("""INSERT INTO omega_subfunction_evidence_events
                (function_id, from_status, to_status, actor, note, created_at)
                VALUES (?, ?, ?, ?, ?, ?)""",
                (function_id, previous, status, actor, note[:1000], now))
        return self.get(function_id)

    def history(self, function_id: str):
        with self._connect() as db:
            rows = db.execute("""SELECT * FROM omega_subfunction_evidence_events
                WHERE function_id=? ORDER BY event_id""", (function_id,)).fetchall()
        return [dict(row) for row in rows]

class OmegaEvidenceFunctionRuntime:
    def __init__(self, omega: Any) -> None:
        self.omega = omega
        self.registry = omega.evidence_function_registry
        self.store = OmegaSubfunctionEvidenceStore(omega.kernel.store.database_path)

    def synchronize(self, registries: list[Any]):
        registered = 0
        for registry in registries:
            for item in registry.list_subfunctions():
                self.store.register(item)
                registered += 1
        return {"registered_count": registered, "evidence_count": len(self.store.list(limit=1000))}

    def list_evidence(self, parent_function_id: str | None = None,
                      status: str | None = None, limit: int = 500):
        return self.store.list(parent_function_id, status, limit)

    def get_evidence(self, function_id: str):
        return self.store.get(function_id)

    def transition(self, function_id: str, status: str, actor: str = "omega", note: str = ""):
        return self.store.transition(function_id, status, actor, note)

    def list_capabilities(self):
        return {
            "parent_function_id": self.registry.parent["function_id"],
            "managed_scope": "all_omega_subfunctions",
            "registry_subfunctions": 100,
            "supported_operations": ["register", "list", "get", "status_transition", "history"],
            "persistent_store": "sqlite",
            "external_dispatch": False,
        }
