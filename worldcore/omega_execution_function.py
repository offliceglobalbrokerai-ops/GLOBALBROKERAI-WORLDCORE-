"""Safe execution-control runtime for OMEGA; external dispatch is disabled."""
from __future__ import annotations
import json
import sqlite3
import uuid
from datetime import datetime, timezone
from typing import Any
from worldcore.omega_execution_function_registry import OMEGA_EXECUTION_CENTER_ID
_STATES = {"queued", "planned", "running", "paused", "completed", "failed", "cancelled"}
_TRANSITIONS = {"queued": {"planned", "cancelled"}, "planned": {"running", "paused", "cancelled"},
 "running": {"paused", "completed", "failed", "cancelled"}, "paused": {"planned", "running", "cancelled"},
 "failed": {"planned", "cancelled"}, "completed": set(), "cancelled": set()}
def _now() -> str: return datetime.now(timezone.utc).isoformat()
class OmegaExecutionTaskStore:
    def __init__(self, database_path: str) -> None:
        self.database_path, self._memory_connection = database_path, None
        self._initialize()
    def _connect(self):
        if self.database_path == ":memory:":
            if self._memory_connection is None:
                self._memory_connection = sqlite3.connect(":memory:", timeout=10)
                self._memory_connection.row_factory = sqlite3.Row
            return self._memory_connection
        connection = sqlite3.connect(self.database_path, timeout=10)
        connection.row_factory = sqlite3.Row
        return connection
    def _initialize(self) -> None:
        with self._connect() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS omega_execution_tasks (
                task_id TEXT PRIMARY KEY, title TEXT NOT NULL, payload_json TEXT NOT NULL,
                state TEXT NOT NULL, actor TEXT NOT NULL, created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL, note TEXT NOT NULL)""")
            db.execute("""CREATE TABLE IF NOT EXISTS omega_execution_task_events (
                event_id INTEGER PRIMARY KEY AUTOINCREMENT, task_id TEXT NOT NULL,
                from_state TEXT, to_state TEXT NOT NULL, actor TEXT NOT NULL,
                note TEXT NOT NULL, created_at TEXT NOT NULL)""")
    @staticmethod
    def _decode(row):
        if row is None: return None
        item = dict(row); item["payload"] = json.loads(item.pop("payload_json")); return item
    def create(self, title: str, payload: dict[str, Any] | None = None, actor: str = "omega") -> dict[str, Any]:
        if not isinstance(title, str) or not title.strip() or len(title) > 500:
            raise ValueError("title must be non-empty text of at most 500 characters")
        data = {} if payload is None else payload
        if not isinstance(data, dict) or len(data) > 64: raise ValueError("payload must be an object with at most 64 fields")
        encoded = json.dumps(data, ensure_ascii=False, sort_keys=True, allow_nan=False)
        task_id, now = str(uuid.uuid4()), _now()
        with self._connect() as db:
            db.execute("INSERT INTO omega_execution_tasks VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                       (task_id, title.strip(), encoded, "queued", actor, now, now, ""))
            db.execute("""INSERT INTO omega_execution_task_events
                (task_id, from_state, to_state, actor, note, created_at) VALUES (?, NULL, ?, ?, ?, ?)""",
                (task_id, "queued", actor, "task created", now))
        return self.get(task_id)
    def get(self, task_id: str) -> dict[str, Any] | None:
        with self._connect() as db:
            return self._decode(db.execute("SELECT * FROM omega_execution_tasks WHERE task_id = ?", (task_id,)).fetchone())
    def list(self, state: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500")
        if state is not None and state not in _STATES: raise ValueError("unknown task state")
        with self._connect() as db:
            query, params = "SELECT * FROM omega_execution_tasks", ()
            if state: query, params = query + " WHERE state = ?", (state,)
            rows = db.execute(query + " ORDER BY created_at DESC LIMIT ?", (*params, limit)).fetchall()
        return [self._decode(row) for row in rows]
    def transition(self, task_id: str, state: str, actor: str = "omega", note: str = "") -> dict[str, Any]:
        if state not in _STATES: raise ValueError("unknown task state")
        with self._connect() as db:
            row = db.execute("SELECT state FROM omega_execution_tasks WHERE task_id = ?", (task_id,)).fetchone()
            if row is None: raise KeyError("Execution task not found")
            previous = row["state"]
            if state not in _TRANSITIONS[previous]: raise ValueError(f"Invalid execution task transition: {previous} -> {state}")
            now = _now()
            db.execute("UPDATE omega_execution_tasks SET state=?, updated_at=?, actor=?, note=? WHERE task_id=?",
                       (state, now, actor, note[:1000], task_id))
            db.execute("""INSERT INTO omega_execution_task_events
                (task_id, from_state, to_state, actor, note, created_at) VALUES (?, ?, ?, ?, ?, ?)""",
                (task_id, previous, state, actor, note[:1000], now))
        return self.get(task_id)
    def history(self, task_id: str) -> list[dict[str, Any]]:
        with self._connect() as db:
            rows = db.execute("SELECT * FROM omega_execution_task_events WHERE task_id=? ORDER BY event_id", (task_id,)).fetchall()
        return [dict(row) for row in rows]
class OmegaExecutionFunctionRuntime:
    def __init__(self, omega: Any) -> None:
        self.omega, self.registry = omega, omega.execution_function_registry
        self.tasks = OmegaExecutionTaskStore(omega.kernel.store.database_path)
        self._domain_handlers = {n: getattr(self, f"_execute_domain_{n:02d}") for n in range(1, 26)}
    def list_capabilities(self) -> dict[str, Any]:
        return {"parent_function_id": OMEGA_EXECUTION_CENTER_ID, "total": 500, "implemented": 500,
                "domain_handler_count": 25, "subfunctions_per_domain": 20, "adapter_required": 500,
                "dispatch_enabled": False, "capabilities": [
                    {**item, "execution_status": "preflight_and_task_ledger",
                     "external_dispatch": "disabled_until_trusted_adapter"}
                    for item in self.registry.list_subfunctions()]}
    def execute(self, function_id: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        if not isinstance(function_id, str): raise TypeError("function_id must be text")
        data = {} if payload is None else payload
        if not isinstance(data, dict) or len(data) > 64: raise ValueError("payload must be an object with at most 64 fields")
        if len(json.dumps(data, ensure_ascii=False, allow_nan=False).encode("utf-8")) > 1_000_000:
            raise ValueError("payload exceeds the 1 MB pre-test limit")
        item = self.registry.get_subfunction(function_id)
        if item is None: raise KeyError("Unknown OMEGA Execution Center subfunction")
        result = self._domain_handlers[item["group_number"]](item, data)
        self.omega.kernel.record_event("omega.execution.subfunction.preflighted",
            {"function_id": function_id, "group_number": item["group_number"],
             "task_id": (result.get("task") or {}).get("task_id"), "dispatch_enabled": False},
            actor_id=str(data.get("actor", "omega")))
        return {"function_id": function_id, "status": "prepared", "executed": True,
                "execution_authorized": False, "dispatch_enabled": False, "result": result}
    def _execute_domain(self, item: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
        action, actor = payload.get("action", "preflight"), payload.get("actor", "omega")
        if not isinstance(action, str) or not action.strip(): raise ValueError("action must be non-empty text")
        if not isinstance(actor, str) or not actor.strip(): raise ValueError("actor must be non-empty text")
        result = {"operation": item["name"], "group": item["group"], "group_number": item["group_number"],
                  "sequence": item["sequence"], "action": action, "accepted": True,
                  "task_ledger_mutation": False, "execution_authorized": False, "dispatch_enabled": False}
        if item["sequence"] == 1:
            result["task"] = self.tasks.create(payload.get("title", item["name"]), payload.get("payload", {}), actor.strip())
            result["task_ledger_mutation"] = True
        elif action == "get_task": result["task"] = self.tasks.get(payload.get("task_id", ""))
        elif action == "list_tasks": result["tasks"] = self.tasks.list(payload.get("state"), payload.get("limit", 100))
        elif action == "transition_task":
            task_id, state = payload.get("task_id", ""), payload.get("state", "")
            if not isinstance(task_id, str) or not isinstance(state, str): raise ValueError("task_id and state must be text")
            result["task"] = self.tasks.transition(task_id, state, actor.strip(), payload.get("note", ""))
            result["task_ledger_mutation"] = True
        return result
    def _execute_domain_01(self, item: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
        """Execution boundary for příjem a registrace úloh."""
        return self._execute_domain(item, payload)

    def _execute_domain_02(self, item: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
        """Execution boundary for analýza a příprava vykonávání."""
        return self._execute_domain(item, payload)

    def _execute_domain_03(self, item: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
        """Execution boundary for oprávnění a bezpečnost provádění."""
        return self._execute_domain(item, payload)

    def _execute_domain_04(self, item: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
        """Execution boundary for plánování a harmonogram."""
        return self._execute_domain(item, payload)

    def _execute_domain_05(self, item: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
        """Execution boundary for řízení vykonávacích front."""
        return self._execute_domain(item, payload)

    def _execute_domain_06(self, item: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
        """Execution boundary for spouštění operací."""
        return self._execute_domain(item, payload)

    def _execute_domain_07(self, item: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
        """Execution boundary for automatizace pracovních procesů."""
        return self._execute_domain(item, payload)

    def _execute_domain_08(self, item: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
        """Execution boundary for řetězení a koordinace úloh."""
        return self._execute_domain(item, payload)

    def _execute_domain_09(self, item: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
        """Execution boundary for správa systémových zdrojů."""
        return self._execute_domain(item, payload)

    def _execute_domain_10(self, item: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
        """Execution boundary for správa zařízení a prostředí."""
        return self._execute_domain(item, payload)

    def _execute_domain_11(self, item: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
        """Execution boundary for integrace a externí konektory."""
        return self._execute_domain(item, payload)

    def _execute_domain_12(self, item: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
        """Execution boundary for správa souborů a dokumentů."""
        return self._execute_domain(item, payload)

    def _execute_domain_13(self, item: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
        """Execution boundary for databázové operace."""
        return self._execute_domain(item, payload)

    def _execute_domain_14(self, item: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
        """Execution boundary for síťové a komunikační operace."""
        return self._execute_domain(item, payload)

    def _execute_domain_15(self, item: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
        """Execution boundary for řízení změn a aktualizací."""
        return self._execute_domain(item, payload)

    def _execute_domain_16(self, item: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
        """Execution boundary for chybové stavy a výjimky."""
        return self._execute_domain(item, payload)

    def _execute_domain_17(self, item: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
        """Execution boundary for obnova a odolnost vykonávání."""
        return self._execute_domain(item, payload)

    def _execute_domain_18(self, item: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
        """Execution boundary for monitoring a dohled."""
        return self._execute_domain(item, payload)

    def _execute_domain_19(self, item: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
        """Execution boundary for evidence a audit vykonávání."""
        return self._execute_domain(item, payload)

    def _execute_domain_20(self, item: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
        """Execution boundary for výsledky a kontrola kvality."""
        return self._execute_domain(item, payload)

    def _execute_domain_21(self, item: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
        """Execution boundary for lidský zásah a schvalování."""
        return self._execute_domain(item, payload)

    def _execute_domain_22(self, item: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
        """Execution boundary for AI řízení a inteligentní vykonávání."""
        return self._execute_domain(item, payload)

    def _execute_domain_23(self, item: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
        """Execution boundary for uživatelské a podnikové operace."""
        return self._execute_domain(item, payload)

    def _execute_domain_24(self, item: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
        """Execution boundary for výkon, optimalizace a škálování."""
        return self._execute_domain(item, payload)

    def _execute_domain_25(self, item: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
        """Execution boundary for centrální řízení a propojení OMEGA."""
        return self._execute_domain(item, payload)

