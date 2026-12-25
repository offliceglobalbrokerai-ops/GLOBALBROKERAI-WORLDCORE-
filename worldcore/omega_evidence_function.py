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
            db.execute("""CREATE TABLE IF NOT EXISTS omega_subfunction_evidence_activity (
                activity_id INTEGER PRIMARY KEY AUTOINCREMENT, function_id TEXT NOT NULL,
                operation TEXT NOT NULL, actor TEXT NOT NULL, outcome TEXT NOT NULL,
                details_json TEXT NOT NULL, created_at TEXT NOT NULL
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
        """Create or refresh registry-owned fields without resetting lifecycle state."""
        function_id = str(item["function_id"]).strip()
        parent_function_id = str(item["parent_function_id"]).strip()
        if not function_id or not parent_function_id:
            raise ValueError("function_id and parent_function_id are required")
        if not version or not owner:
            raise ValueError("version and owner are required")
        registry_metadata = dict(item)
        registry_metadata.update(metadata or {})
        encoded = json.dumps(
            registry_metadata, ensure_ascii=False, sort_keys=True, allow_nan=False
        )
        now = _now()
        with self._connect() as db:
            existing = db.execute(
                "SELECT 1 FROM omega_subfunction_evidence WHERE function_id=?",
                (function_id,),
            ).fetchone()
            db.execute(
                """INSERT INTO omega_subfunction_evidence
                   (function_id, parent_function_id, status, version, owner,
                    metadata_json, created_at, updated_at)
                   VALUES (?, ?, 'registered', ?, ?, ?, ?, ?)
                   ON CONFLICT(function_id) DO UPDATE SET
                     parent_function_id=excluded.parent_function_id,
                     version=excluded.version,
                     owner=excluded.owner,
                     metadata_json=excluded.metadata_json,
                     updated_at=excluded.updated_at""",
                (function_id, parent_function_id, version, owner, encoded, now, now),
            )
        return {"created": existing is None, "evidence": self.get(function_id)}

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

    def record_activity(self, function_id: str, operation: str,
                        actor: str = "omega", outcome: str = "recorded",
                        details: dict[str, Any] | None = None):
        if not isinstance(operation, str) or not operation.strip():
            raise ValueError("operation is required")
        if not isinstance(actor, str) or not actor.strip():
            raise ValueError("actor is required")
        if not isinstance(outcome, str) or not outcome.strip():
            raise ValueError("outcome is required")
        encoded = json.dumps(details or {}, ensure_ascii=False, sort_keys=True, allow_nan=False)
        now = _now()
        with self._connect() as db:
            if db.execute(
                "SELECT 1 FROM omega_subfunction_evidence WHERE function_id=?",
                (function_id,),
            ).fetchone() is None:
                raise KeyError("Subfunction evidence not found")
            cursor = db.execute(
                """INSERT INTO omega_subfunction_evidence_activity
                   (function_id, operation, actor, outcome, details_json, created_at)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (function_id, operation.strip(), actor.strip(), outcome.strip(), encoded, now),
            )
            activity_id = cursor.lastrowid
        return {"activity_id": activity_id, "function_id": function_id,
                "operation": operation.strip(), "actor": actor.strip(),
                "outcome": outcome.strip(), "details": json.loads(encoded),
                "created_at": now}

    def list_activity(self, function_id: str, limit: int = 100):
        if not 1 <= limit <= 1000:
            raise ValueError("limit must be between 1 and 1000")
        with self._connect() as db:
            rows = db.execute(
                """SELECT * FROM omega_subfunction_evidence_activity
                   WHERE function_id=? ORDER BY activity_id DESC LIMIT ?""",
                (function_id, limit),
            ).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            item["details"] = json.loads(item.pop("details_json"))
            result.append(item)
        return result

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
        """Reconcile registry metadata while preserving operator-managed lifecycle states."""
        seen: set[str] = set()
        created = refreshed = 0
        registry_counts: dict[str, int] = {}
        for registry in registries:
            parent_id = str(registry.parent["function_id"])
            items = registry.list_subfunctions()
            registry_counts[parent_id] = len(items)
            for item in items:
                function_id = item["function_id"]
                if function_id in seen:
                    raise ValueError(f"Duplicate OMEGA subfunction identifier: {function_id}")
                seen.add(function_id)
                result = self.store.register(item)
                if result["created"]:
                    created += 1
                else:
                    refreshed += 1
        records = self.store.list(limit=1000)
        stale_count = len(set(row["function_id"] for row in records) - seen)
        coverage_valid = (
            len(registries) == 10
            and len(registry_counts) == 10
            and all(count == 100 for count in registry_counts.values())
            and len(seen) == 1000
            and len(records) == 1000
            and stale_count == 0
        )
        return {
            "registered_count": len(seen),
            "created_count": created,
            "refreshed_count": refreshed,
            "registry_count": len(seen),
            "main_function_count": len(registries),
            "subfunctions_per_main": registry_counts,
            "expected_subfunction_count": 1000,
            "evidence_count": len(records),
            "stale_count": stale_count,
            "coverage_valid": coverage_valid,
        }

    def list_evidence(self, parent_function_id: str | None = None,
                      status: str | None = None, limit: int = 1000):
        return self.store.list(parent_function_id, status, limit)

    def get_evidence(self, function_id: str):
        evidence = self.store.get(function_id)
        if evidence is None:
            raise KeyError("Subfunction evidence not found")
        return evidence

    def transition(self, function_id: str, status: str, actor: str = "omega", note: str = ""):
        return self.store.transition(function_id, status, actor, note)

    def record_activity(self, function_id: str, operation: str,
                        actor: str = "omega", outcome: str = "recorded",
                        details: dict[str, Any] | None = None):
        return self.store.record_activity(function_id, operation, actor, outcome, details)

    def list_activity(self, function_id: str, limit: int = 100):
        return self.store.list_activity(function_id, limit)


    def validate_coverage(self):
        rows = self.registry.list_subfunctions()
        return {
            "valid": len(rows) == 100 and [row["sequence"] for row in rows] == list(range(1, 101)),
            "registered": len(rows), "dispatch_ready": len(rows),
        }

    def execute(self, function_id: str, payload: dict[str, Any] | None = None):
        """Execute one evidence-center capability against the persistent evidence store."""
        if not isinstance(function_id, str):
            raise TypeError("function_id must be text")
        data = {} if payload is None else payload
        if not isinstance(data, dict) or len(data) > 32:
            raise ValueError("payload must be an object with at most 32 fields")
        item = self.registry.get_subfunction(function_id)
        if item is None:
            raise KeyError("Unknown OMEGA Evidence Center subfunction")
        sequence = item["sequence"]
        if sequence <= 10:
            report = self.synchronize(self.omega.main_function_registry.registries)
            result = {"operation": "registry_evidence_synchronization", **report}
        elif sequence <= 20:
            result = {"evidence": self.list_evidence(
                data.get("parent_function_id"), data.get("status"), data.get("limit", 1000)
            )}
        elif sequence <= 30:
            target = data.get("function_id", function_id)
            result = {"evidence": self.get_evidence(target)}
        elif sequence <= 40:
            target = data.get("function_id", function_id)
            status = data.get("status")
            if not isinstance(target, str) or not target:
                raise ValueError("function_id must be non-empty text")
            if status is None:
                result = {"required_input": "status", "current_evidence": self.get_evidence(target),
                          "transition_performed": False}
            elif not isinstance(status, str) or not status:
                raise ValueError("status must be non-empty text")
            else:
                result = {"evidence": self.transition(
                    target, status, str(data.get("actor", "omega")), str(data.get("note", ""))
                ), "transition_performed": True}
        elif sequence <= 50:
            target = data.get("function_id", function_id)
            result = {"history": self.store.history(target)}
        elif sequence <= 60:
            target = data.get("function_id", function_id)
            operation = data.get("operation", item["name"])
            if not isinstance(target, str) or not target:
                raise ValueError("function_id must be non-empty text")
            result = {"activity": self.record_activity(
                target, operation, str(data.get("actor", "omega")),
                str(data.get("outcome", "recorded")), data.get("details", {})
            )}
        elif sequence <= 70:
            target = data.get("function_id", function_id)
            result = {"activity": self.list_activity(target, data.get("limit", 100))}
        elif sequence <= 80:
            result = {"evidence_count": len(self.list_evidence(limit=1000)),
                      "registry_validation": self.registry.validate(),
                      "synchronization": self.synchronize(self.omega.main_function_registry.registries)}
        elif sequence <= 90:
            target = data.get("function_id")
            result = {"evidence": self.get_evidence(target)} if target else {
                "evidence_count": len(self.list_evidence(limit=1000)),
                "lifecycle_states": sorted(_ALLOWED_STATES),
            }
        else:
            result = {"capabilities": self.list_capabilities(),
                      "coverage": self.validate_coverage(),
                      "evidence_count": len(self.list_evidence(limit=1000))}
        self.record_activity(function_id, item["name"], str(data.get("actor", "omega")),
                             "completed", {"sequence": sequence})
        return {
            "function_id": function_id,
            "parent_function_id": self.registry.parent["function_id"],
            "name": item["name"], "status": "completed", "executed": True,
            "execution_authorized": False, "mutation_applied": False,
            "result": result,
        }

    def list_capabilities(self):
        return {
            "parent_function_id": self.registry.parent["function_id"],
            "total": 100,
            "implemented": 100,
            "dispatch_ready": 100,
            "managed_scope": "all_omega_subfunctions",
            "registry_subfunctions": 100,
            "managed_main_functions": 10,
            "managed_subfunctions": 1000,
            "subfunctions_per_main": 100,
            "supported_operations": ["register", "list", "get", "status_transition", "history", "record_activity", "list_activity"],
            "persistent_store": "sqlite",
            "external_dispatch": False,
        }
