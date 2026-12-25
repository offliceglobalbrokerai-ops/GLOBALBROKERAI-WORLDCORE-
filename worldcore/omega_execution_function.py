"""Safe, durable task ledger for OMEGA execution operations.

This runtime records and validates task lifecycle. It does not execute arbitrary
commands, code, or external work. Dispatch requires a separately registered,
authorized executor and is intentionally fail-closed.
"""
from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from typing import Any

from worldcore.omega_execution_function_registry import OMEGA_EXECUTION_CENTER_ID

_STATES = {"queued", "planned", "running", "paused", "completed", "failed", "cancelled"}
_TRANSITIONS = {
    "queued": {"planned", "cancelled"},
    "planned": {"running", "paused", "cancelled"},
    "running": {"paused", "completed", "failed", "cancelled"},
    "paused": {"planned", "running", "cancelled"},
    "failed": {"planned", "cancelled"},
    "completed": set(),
    "cancelled": set(),
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class OmegaExecutionTaskStore:
    def __init__(self, database_path: str) -> None:
        self.database_path = database_path
        self._memory_connection = None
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
            db.execute("""
                CREATE TABLE IF NOT EXISTS omega_execution_tasks (
                    task_id TEXT PRIMARY KEY, title TEXT NOT NULL, payload_json TEXT NOT NULL,
                    state TEXT NOT NULL, actor TEXT NOT NULL, created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL, note TEXT NOT NULL
                )
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS omega_execution_task_events (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT, task_id TEXT NOT NULL,
                    from_state TEXT, to_state TEXT NOT NULL, actor TEXT NOT NULL,
                    note TEXT NOT NULL, created_at TEXT NOT NULL
                )
            """)

    @staticmethod
    def _decode(row):
        if row is None:
            return None
        item = dict(row)
        item["payload"] = json.loads(item.pop("payload_json"))
        return item

    def create(self, title: str, payload: dict[str, Any] | None = None,
               actor: str = "omega") -> dict[str, Any]:
        if not isinstance(title, str) or not title.strip() or len(title) > 500:
            raise ValueError("title must be non-empty text of at most 500 characters")
        data = {} if payload is None else payload
        if not isinstance(data, dict) or len(data) > 64:
            raise ValueError("payload must be an object with at most 64 fields")
        encoded = json.dumps(data, ensure_ascii=False, sort_keys=True, allow_nan=False)
        task_id, now = str(uuid.uuid4()), _now()
        with self._connect() as db:
            db.execute(
                "INSERT INTO omega_execution_tasks VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (task_id, title.strip(), encoded, "queued", actor, now, now, ""),
            )
            db.execute(
                "INSERT INTO omega_execution_task_events "
                "(task_id, from_state, to_state, actor, note, created_at) VALUES (?, NULL, ?, ?, ?, ?)",
                (task_id, "queued", actor, "task created", now),
            )
        return self.get(task_id)

    def get(self, task_id: str) -> dict[str, Any] | None:
        with self._connect() as db:
            return self._decode(db.execute(
                "SELECT * FROM omega_execution_tasks WHERE task_id = ?", (task_id,)
            ).fetchone())

    def list(self, state: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        if not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500")
        if state is not None and state not in _STATES:
            raise ValueError("unknown task state")
        with self._connect() as db:
            if state:
                rows = db.execute(
                    "SELECT * FROM omega_execution_tasks WHERE state = ? ORDER BY created_at DESC LIMIT ?",
                    (state, limit),
                ).fetchall()
            else:
                rows = db.execute(
                    "SELECT * FROM omega_execution_tasks ORDER BY created_at DESC LIMIT ?", (limit,)
                ).fetchall()
        return [self._decode(row) for row in rows]

    def transition(self, task_id: str, state: str, actor: str = "omega",
                   note: str = "") -> dict[str, Any]:
        if state not in _STATES:
            raise ValueError("unknown task state")
        with self._connect() as db:
            row = db.execute(
                "SELECT state FROM omega_execution_tasks WHERE task_id = ?", (task_id,)
            ).fetchone()
            if row is None:
                raise KeyError("Execution task not found")
            previous = row["state"]
            if state not in _TRANSITIONS[previous]:
                raise ValueError(f"Invalid execution task transition: {previous} -> {state}")
            now = _now()
            db.execute(
                "UPDATE omega_execution_tasks SET state = ?, updated_at = ?, actor = ?, note = ? WHERE task_id = ?",
                (state, now, actor, note[:1000], task_id),
            )
            db.execute(
                "INSERT INTO omega_execution_task_events "
                "(task_id, from_state, to_state, actor, note, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (task_id, previous, state, actor, note[:1000], now),
            )
        return self.get(task_id)

    def history(self, task_id: str) -> list[dict[str, Any]]:
        with self._connect() as db:
            rows = db.execute(
                "SELECT * FROM omega_execution_task_events WHERE task_id = ? ORDER BY event_id",
                (task_id,),
            ).fetchall()
        return [dict(row) for row in rows]


class OmegaExecutionFunctionRuntime:
    def __init__(self, omega: Any) -> None:
        self.omega = omega
        self.registry = omega.execution_function_registry
        self.tasks = OmegaExecutionTaskStore(omega.kernel.store.database_path)

    @staticmethod
    def _route_kind(sequence: int) -> str:
        concrete = {
            1: "create_task", 2: "get_task", 3: "list_tasks",
            37: "pause_task", 38: "resume_task", 39: "cancel_task",
            89: "complete_task",
        }
        return concrete.get(sequence, "record_only_placeholder")

    def validate_coverage(self) -> dict[str, Any]:
        items = self.registry.list_subfunctions()
        sequences = [item["sequence"] for item in items]
        expected = list(range(1, 101))
        return {
            "valid": sequences == expected and len(items) == 100
                     and len({item["function_id"] for item in items}) == 100,
            "registered": len(items),
            "dispatch_routes": len(sequences),
            "missing_sequences": sorted(set(expected) - set(sequences)),
            "duplicate_sequences": sorted(
                value for value in set(sequences) if sequences.count(value) > 1
            ),
        }

    def list_capabilities(self) -> dict[str, Any]:
        items = self.registry.list_subfunctions()
        capabilities = [{
            **item,
            "handler": self._route_kind(item["sequence"]),
            "execution_status": (
                "task_ledger_operation"
                if self._route_kind(item["sequence"]) != "record_only_placeholder"
                else "record_only_placeholder"
            ),
            "external_dispatch": "not_configured",
        } for item in items]
        concrete_count = sum(
            item["handler"] != "record_only_placeholder" for item in capabilities
        )
        return {
            "parent_function_id": OMEGA_EXECUTION_CENTER_ID,
            "total": len(items),
            "dispatch_routes": len(items),
            "implemented_stateful_routes": concrete_count,
            "record_only_placeholder_routes": len(items) - concrete_count,
            "distinct_handler_kinds": len({item["handler"] for item in capabilities}),
            "execution_mode": "persistent_task_ledger_only",
            "dispatch_enabled": False,
            "execution_authorized": False,
            "coverage": self.validate_coverage(),
            "capabilities": capabilities,
        }

    def execute(self, function_id: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        if not isinstance(function_id, str):
            raise TypeError("function_id must be text")
        data = {} if payload is None else payload
        if not isinstance(data, dict) or len(data) > 64:
            raise ValueError("payload must be an object with at most 64 fields")
        item = self.registry.get_subfunction(function_id)
        if item is None:
            raise KeyError("Unknown OMEGA Execution Center subfunction")
        result = {"function_id": function_id, "sequence": item["sequence"],
                  "operation": item["name"], "dispatch_enabled": False}
        if item["sequence"] == 1:
            task = self.tasks.create(data.get("title", ""), data.get("payload"), data.get("actor", "omega"))
            result["task"] = task
        elif item["sequence"] == 2:
            result["task"] = self.tasks.get(data.get("task_id", ""))
        elif item["sequence"] == 3:
            result["tasks"] = self.tasks.list(data.get("state"), data.get("limit", 100))
        elif item["sequence"] in {37, 38, 39, 89}:
            states = {37: "paused", 38: "running", 39: "cancelled", 89: "completed"}
            task = self.tasks.transition(data.get("task_id", ""), states[item["sequence"]],
                                         data.get("actor", "omega"), data.get("note", ""))
            result["task"] = task
        else:
            result["accepted"] = True
            result["mutation_applied"] = False
        self.omega.kernel.record_event(
            "omega.execution.subfunction.executed",
            {"function_id": function_id, "sequence": item["sequence"],
             "task_id": (result.get("task") or {}).get("task_id")},
            actor_id=str(data.get("actor", "omega")),
        )
        return {
            "function_id": function_id, "status": "completed", "executed": True,
            "execution_authorized": False, "result": result,
        }
