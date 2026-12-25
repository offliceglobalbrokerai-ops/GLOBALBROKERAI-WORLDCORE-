"""Tenant-scoped, preflight-only runtime for AI Orchestrator functions 005–008."""
from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from threading import RLock
from typing import Any

from worldcore.ai_orchestrator_batch_registry import AIOrchestratorBatchRegistry

_MAX_PAYLOAD_BYTES = 1_000_000
_MAX_FIELDS = 64

def _now() -> str:
    return datetime.now(timezone.utc).isoformat()

class AIOrchestratorBatchRuntime:
    """Executes bounded local operations; external plugin/tool dispatch is disabled."""
    def __init__(
        self, database_path: str,
        registry: AIOrchestratorBatchRegistry | None = None,
    ) -> None:
        self.database_path = str(database_path)
        self.registry = registry or AIOrchestratorBatchRegistry()
        self._lock = RLock()
        self._memory: sqlite3.Connection | None = None
        self._handlers = {}
        parent_ids = (
            "ai_orchestrator.005", "ai_orchestrator.006",
            "ai_orchestrator.007", "ai_orchestrator.008",
        )
        for parent_id in parent_ids:
            self._handlers[parent_id] = {
                group: getattr(self, f"_execute_domain_{group:02d}") for group in range(1, 26)
            }
        with self._connect() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS ai_orchestrator_batch_records (
                tenant_id TEXT NOT NULL, parent_id TEXT NOT NULL, record_id TEXT NOT NULL,
                record_type TEXT NOT NULL, payload_json TEXT NOT NULL, status TEXT NOT NULL,
                created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
                PRIMARY KEY (tenant_id, parent_id, record_id))""")
            db.execute("""CREATE INDEX IF NOT EXISTS idx_ai_orch_batch_status
                ON ai_orchestrator_batch_records(tenant_id, parent_id, status)""")
            db.execute("""CREATE TABLE IF NOT EXISTS ai_orchestrator_batch_events (
                event_id INTEGER PRIMARY KEY AUTOINCREMENT, tenant_id TEXT NOT NULL,
                parent_id TEXT NOT NULL, function_id TEXT NOT NULL, record_id TEXT,
                operation TEXT NOT NULL, actor TEXT NOT NULL, details_json TEXT NOT NULL,
                created_at TEXT NOT NULL)""")
            db.execute("""CREATE INDEX IF NOT EXISTS idx_ai_orch_batch_events
                ON ai_orchestrator_batch_events(tenant_id, parent_id, event_id)""")

    def _connect(self):
        if self.database_path == ":memory:":
            if self._memory is None:
                self._memory = sqlite3.connect(":memory:", timeout=10, check_same_thread=False)
                self._memory.row_factory = sqlite3.Row
            return _Connection(self._memory, close=False, lock=self._lock)
        db = sqlite3.connect(self.database_path, timeout=10)
        db.row_factory = sqlite3.Row
        return _Connection(db, close=True, lock=self._lock)

    def close(self) -> None:
        with self._lock:
            if self._memory is not None:
                self._memory.close()
                self._memory = None

    @staticmethod
    def _validate_tenant(tenant_id: str) -> str:
        if not isinstance(tenant_id, str) or not tenant_id.strip() or len(tenant_id) > 128:
            raise ValueError("tenant_id must be non-empty text of at most 128 characters")
        return tenant_id.strip()

    @staticmethod
    def _encode(payload: dict[str, Any]) -> str:
        if not isinstance(payload, dict) or len(payload) > _MAX_FIELDS:
            raise ValueError("payload must be an object with at most 64 fields")
        try:
            encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, allow_nan=False)
        except (TypeError, ValueError) as exc:
            raise ValueError("payload must contain JSON-compatible values") from exc
        if len(encoded.encode("utf-8")) > _MAX_PAYLOAD_BYTES:
            raise ValueError("payload exceeds 1 MB")
        return encoded

    @staticmethod
    def _decode(row):
        if row is None:
            return None
        result = dict(row)
        result["payload"] = json.loads(result.pop("payload_json"))
        return result

    def _record_event(
        self, db, tenant_id, parent_id, function_id, record_id,
        operation, actor, details,
    ):
        db.execute("""INSERT INTO ai_orchestrator_batch_events
            (tenant_id,parent_id,function_id,record_id,operation,actor,details_json,created_at)
            VALUES (?,?,?,?,?,?,?,?)""",
            (tenant_id,parent_id,function_id,record_id,operation,actor,
             self._encode(details),_now()))

    def execute(self, function_id: str, payload: dict[str, Any] | None = None,
                tenant_id: str = "default") -> dict[str, Any]:
        item = self.registry.get_subfunction(function_id)
        if item is None:
            raise KeyError("Unknown AI Orchestrator subfunction")
        tenant = self._validate_tenant(tenant_id)
        data = {} if payload is None else payload
        encoded = self._encode(data)
        actor = data.get("actor", "omega")
        if (
            not isinstance(actor, str) or not actor.strip()
            or len(actor) > 128 or not actor.isprintable()
        ):
            raise ValueError("actor must be printable text of 1 to 128 characters")
        parent_id = item["parent_function_id"]
        result = self._handlers[parent_id][item["group_number"]](item, data, tenant, actor.strip())
        with self._connect() as db:
            self._record_event(db, tenant, parent_id, function_id,
                result.get("record_id"), item["name"], actor.strip(),
                {"action_index": item["action_index"], "status": result["status"],
                 "external_dispatch": False})
        return {"function_id": function_id, "parent_function_id": parent_id,
                "tenant_id": tenant, "status": result["status"], "executed": True,
                "external_dispatch": False, "result": result}

    def _execute_domain(self, item, payload, tenant, actor):
        """Shared domain contract; the 25 bound methods preserve explicit dispatch boundaries."""
        parent = item["parent_function_id"]
        action = item["action_index"]
        record_id = payload.get("record_id")
        record_type = parent.rsplit(".", 1)[-1]
        if action == 1:
            self._encode(payload)
            return {"status": "validated", "valid": True, "record_id": record_id}
        if action == 2:
            body = payload.get("data", {})
            encoded = self._encode(body)
            record_id = str(uuid.uuid4())
            now = _now()
            with self._connect() as db:
                db.execute("""INSERT INTO ai_orchestrator_batch_records
                    (tenant_id, parent_id, record_id, record_type, payload_json,
                     status, created_at, updated_at)
                    VALUES (?,?,?,?,?,?,?,?)""",
                    (tenant,parent,record_id,record_type,encoded,"registered",now,now))
            return {"status": "created", "record_id": record_id}
        if action in (3, 5, 6, 7, 8, 9, 18, 19):
            if not isinstance(record_id, str) or not record_id:
                return {"status": "needs_input", "required": ["record_id"]}
            with self._connect() as db:
                row = db.execute("""SELECT * FROM ai_orchestrator_batch_records
                    WHERE tenant_id=? AND parent_id=? AND record_id=?""",
                    (tenant,parent,record_id)).fetchone()
                if row is None:
                    raise KeyError("Record not found in this tenant")
                if action == 5:
                    body = payload.get("data", {})
                    encoded = self._encode(body)
                    db.execute(
                        """UPDATE ai_orchestrator_batch_records
                           SET payload_json=?, updated_at=?
                        WHERE tenant_id=? AND parent_id=? AND record_id=?""",
                        (encoded,_now(),tenant,parent,record_id))
                    return {"status":"updated","record_id":record_id}
                if action in (6,7,8,9):
                    new_state = {6:"planned",7:"paused",8:"active",9:"cancelled"}[action]
                    db.execute("""UPDATE ai_orchestrator_batch_records SET status=?,updated_at=?
                        WHERE tenant_id=? AND parent_id=? AND record_id=?""",
                        (new_state,_now(),tenant,parent,record_id))
                    return {"status":new_state,"record_id":record_id}
                record = self._decode(row)
                if action == 18:
                    events = db.execute(
                        """SELECT operation, actor, created_at
                           FROM ai_orchestrator_batch_events
                        WHERE tenant_id=? AND parent_id=? AND record_id=? ORDER BY event_id""",
                        (tenant,parent,record_id)).fetchall()
                    return {
                        "status": "history", "record_id": record_id,
                        "events": [dict(x) for x in events],
                    }
                return {"status":"exported" if action == 19 else "retrieved","record":record}
        if action == 4 or action == 15:
            with self._connect() as db:
                rows = db.execute("""SELECT * FROM ai_orchestrator_batch_records
                    WHERE tenant_id=? AND parent_id=? ORDER BY created_at DESC LIMIT ?""",
                    (tenant,parent,min(max(int(payload.get("limit",100)),1),500))).fetchall()
            if action == 15:
                return {"status":"metrics","count":len(rows)}
            return {"status":"listed","records":[self._decode(row) for row in rows]}
        if action in (10,11,12,13,14,16,17,20):
            # Planning, policy, routing, simulation and tool execution are advisory/preflight only.
            if action == 16:
                return {"status":"approval_required","authorized":False,"external_dispatch":False}
            if action == 13:
                return {"status":"simulated","executed":False,"external_dispatch":False}
            if action == 17:
                return {"status":"route_recommendation","selected":False,"external_dispatch":False}
            return {"status":"checked","valid":True,"external_dispatch":False}
        raise ValueError("Unsupported operation index")

    def _execute_domain_01(self, item, payload, tenant, actor):
        """Domain 1: explicit bounded execution boundary."""
        return self._execute_domain(item, payload, tenant, actor)

    def _execute_domain_02(self, item, payload, tenant, actor):
        """Domain 2: explicit bounded execution boundary."""
        return self._execute_domain(item, payload, tenant, actor)

    def _execute_domain_03(self, item, payload, tenant, actor):
        """Domain 3: explicit bounded execution boundary."""
        return self._execute_domain(item, payload, tenant, actor)

    def _execute_domain_04(self, item, payload, tenant, actor):
        """Domain 4: explicit bounded execution boundary."""
        return self._execute_domain(item, payload, tenant, actor)

    def _execute_domain_05(self, item, payload, tenant, actor):
        """Domain 5: explicit bounded execution boundary."""
        return self._execute_domain(item, payload, tenant, actor)

    def _execute_domain_06(self, item, payload, tenant, actor):
        """Domain 6: explicit bounded execution boundary."""
        return self._execute_domain(item, payload, tenant, actor)

    def _execute_domain_07(self, item, payload, tenant, actor):
        """Domain 7: explicit bounded execution boundary."""
        return self._execute_domain(item, payload, tenant, actor)

    def _execute_domain_08(self, item, payload, tenant, actor):
        """Domain 8: explicit bounded execution boundary."""
        return self._execute_domain(item, payload, tenant, actor)

    def _execute_domain_09(self, item, payload, tenant, actor):
        """Domain 9: explicit bounded execution boundary."""
        return self._execute_domain(item, payload, tenant, actor)

    def _execute_domain_10(self, item, payload, tenant, actor):
        """Domain 10: explicit bounded execution boundary."""
        return self._execute_domain(item, payload, tenant, actor)

    def _execute_domain_11(self, item, payload, tenant, actor):
        """Domain 11: explicit bounded execution boundary."""
        return self._execute_domain(item, payload, tenant, actor)

    def _execute_domain_12(self, item, payload, tenant, actor):
        """Domain 12: explicit bounded execution boundary."""
        return self._execute_domain(item, payload, tenant, actor)

    def _execute_domain_13(self, item, payload, tenant, actor):
        """Domain 13: explicit bounded execution boundary."""
        return self._execute_domain(item, payload, tenant, actor)

    def _execute_domain_14(self, item, payload, tenant, actor):
        """Domain 14: explicit bounded execution boundary."""
        return self._execute_domain(item, payload, tenant, actor)

    def _execute_domain_15(self, item, payload, tenant, actor):
        """Domain 15: explicit bounded execution boundary."""
        return self._execute_domain(item, payload, tenant, actor)

    def _execute_domain_16(self, item, payload, tenant, actor):
        """Domain 16: explicit bounded execution boundary."""
        return self._execute_domain(item, payload, tenant, actor)

    def _execute_domain_17(self, item, payload, tenant, actor):
        """Domain 17: explicit bounded execution boundary."""
        return self._execute_domain(item, payload, tenant, actor)

    def _execute_domain_18(self, item, payload, tenant, actor):
        """Domain 18: explicit bounded execution boundary."""
        return self._execute_domain(item, payload, tenant, actor)

    def _execute_domain_19(self, item, payload, tenant, actor):
        """Domain 19: explicit bounded execution boundary."""
        return self._execute_domain(item, payload, tenant, actor)

    def _execute_domain_20(self, item, payload, tenant, actor):
        """Domain 20: explicit bounded execution boundary."""
        return self._execute_domain(item, payload, tenant, actor)

    def _execute_domain_21(self, item, payload, tenant, actor):
        """Domain 21: explicit bounded execution boundary."""
        return self._execute_domain(item, payload, tenant, actor)

    def _execute_domain_22(self, item, payload, tenant, actor):
        """Domain 22: explicit bounded execution boundary."""
        return self._execute_domain(item, payload, tenant, actor)

    def _execute_domain_23(self, item, payload, tenant, actor):
        """Domain 23: explicit bounded execution boundary."""
        return self._execute_domain(item, payload, tenant, actor)

    def _execute_domain_24(self, item, payload, tenant, actor):
        """Domain 24: explicit bounded execution boundary."""
        return self._execute_domain(item, payload, tenant, actor)

    def _execute_domain_25(self, item, payload, tenant, actor):
        """Domain 25: explicit bounded execution boundary."""
        return self._execute_domain(item, payload, tenant, actor)


class _Connection:
    def __init__(self, connection, close: bool, lock: RLock):
        self.connection, self.close_connection, self.lock = connection, close, lock
    def __enter__(self):
        self.lock.acquire()
        return self.connection
    def __exit__(self, exc_type, exc, tb):
        try:
            if exc_type is None: self.connection.commit()
            else: self.connection.rollback()
            if self.close_connection: self.connection.close()
        finally:
            self.lock.release()
