"""Durable SQLite queue for OMEGA specialist-agent tasks.

This store contains agent task data, not kernel authority, credentials, legal records,
or payment state. Claims are fenced with random tokens and recoverable leases.
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from threading import RLock
from typing import Any
from uuid import uuid4


_MAX_QUEUED_TASKS = 10_000
_MAX_RESULT_BYTES = 1_048_576


class AgentTaskStore:
    """Persist specialist-agent task state independently from the kernel registry."""

    def __init__(self, database_path: str | Path = ":memory:") -> None:
        self.database_path = str(database_path)
        self._lock = RLock()
        if self.database_path != ":memory:":
            Path(self.database_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        self._connection = sqlite3.connect(
            self.database_path, timeout=10, check_same_thread=False
        )
        self._connection.row_factory = sqlite3.Row
        self._initialize()

    def _initialize(self) -> None:
        with self._lock, self._connection:
            existing = self._connection.execute(
                "SELECT sql FROM sqlite_master WHERE type='table' AND name='omega_agent_tasks'"
            ).fetchone()
            if existing is not None:
                columns = {
                    row["name"] for row in
                    self._connection.execute("PRAGMA table_info(omega_agent_tasks)").fetchall()
                }
                needs_rebuild = "'cancelled'" not in str(existing["sql"])
                if needs_rebuild:
                    self._connection.execute("DROP INDEX IF EXISTS idx_omega_agent_tasks_queue")
                    self._connection.execute(
                        "ALTER TABLE omega_agent_tasks RENAME TO omega_agent_tasks_legacy"
                    )
                    self._connection.execute("""CREATE TABLE omega_agent_tasks (
                        task_id TEXT PRIMARY KEY, tenant_id TEXT NOT NULL DEFAULT 'system',
                        agent_id TEXT NOT NULL, objective TEXT NOT NULL,
                        state TEXT NOT NULL CHECK(state IN ('queued','running','succeeded','failed','cancelled')),
                        result TEXT, error TEXT,
                        created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                        updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                        claimed_at TEXT, claim_token TEXT,
                        attempt_count INTEGER NOT NULL DEFAULT 0,
                        cancel_requested INTEGER NOT NULL DEFAULT 0)""")
                    attempt_expr = "attempt_count" if "attempt_count" in columns else "0"
                    cancel_expr = "cancel_requested" if "cancel_requested" in columns else "0"
                    tenant_expr = "tenant_id" if "tenant_id" in columns else "'system'"
                    self._connection.execute(
                        f"""INSERT INTO omega_agent_tasks
                            (task_id,tenant_id,agent_id,objective,state,result,error,
                             created_at,updated_at,claimed_at,claim_token,attempt_count,cancel_requested)
                            SELECT task_id,{tenant_expr},agent_id,objective,state,result,error,
                                   created_at,updated_at,claimed_at,claim_token,
                                   {attempt_expr},{cancel_expr}
                            FROM omega_agent_tasks_legacy"""
                    )
                    self._connection.execute("DROP TABLE omega_agent_tasks_legacy")
                elif "tenant_id" not in columns:
                    self._connection.execute(
                        "ALTER TABLE omega_agent_tasks ADD COLUMN tenant_id TEXT NOT NULL DEFAULT 'system'"
                    )
            else:
                self._connection.execute("""CREATE TABLE omega_agent_tasks (
                    task_id TEXT PRIMARY KEY, tenant_id TEXT NOT NULL DEFAULT 'system',
                    agent_id TEXT NOT NULL, objective TEXT NOT NULL,
                    state TEXT NOT NULL CHECK(state IN ('queued','running','succeeded','failed','cancelled')),
                    result TEXT, error TEXT,
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    claimed_at TEXT, claim_token TEXT,
                    attempt_count INTEGER NOT NULL DEFAULT 0,
                    cancel_requested INTEGER NOT NULL DEFAULT 0)""")
                columns = {
                    row["name"] for row in
                    self._connection.execute("PRAGMA table_info(omega_agent_tasks)").fetchall()
                }
            columns = {
                row["name"] for row in
                self._connection.execute("PRAGMA table_info(omega_agent_tasks)").fetchall()
            }
            if "tenant_id" not in columns:
                self._connection.execute(
                    "ALTER TABLE omega_agent_tasks ADD COLUMN tenant_id TEXT NOT NULL DEFAULT 'system'"
                )
            if "attempt_count" not in columns:
                self._connection.execute(
                    "ALTER TABLE omega_agent_tasks ADD COLUMN attempt_count INTEGER NOT NULL DEFAULT 0"
                )
            if "cancel_requested" not in columns:
                self._connection.execute(
                    "ALTER TABLE omega_agent_tasks ADD COLUMN cancel_requested INTEGER NOT NULL DEFAULT 0"
                )
            self._connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_omega_agent_tasks_queue "
                "ON omega_agent_tasks(tenant_id,state,cancel_requested,created_at,task_id)"
            )

    @staticmethod
    def _decode(row: sqlite3.Row) -> dict[str, Any]:
        item = dict(row)
        item["result"] = json.loads(item["result"]) if item["result"] is not None else None
        item.pop("claim_token", None)
        item["attempt_count"] = int(item.get("attempt_count", 0))
        item["cancel_requested"] = bool(item.get("cancel_requested", 0))
        return item

    def create_task(self, task_id: str, agent_id: str, objective: str) -> dict[str, Any]:
        if not isinstance(task_id, str) or not task_id.strip() or len(task_id) > 128:
            raise ValueError("task_id must be a non-empty string of at most 128 characters")
        if not isinstance(agent_id, str) or not agent_id:
            raise ValueError("agent_id must be non-empty")
        if not isinstance(objective, str) or not objective.strip() or len(objective) > 20_000:
            raise ValueError("objective must contain 1 to 20000 characters")
        with self._lock, self._connection:
            self._connection.execute("BEGIN IMMEDIATE")
            queued = self._connection.execute(
                "SELECT COUNT(*) FROM omega_agent_tasks WHERE state='queued'"
            ).fetchone()[0]
            if int(queued) >= _MAX_QUEUED_TASKS:
                raise ValueError("agent task queue is full")
            self._connection.execute(
                """INSERT INTO omega_agent_tasks(task_id, agent_id, objective, state)
                   VALUES (?, ?, ?, 'queued')""",
                (task_id, agent_id, objective.strip()),
            )
            row = self._connection.execute(
                "SELECT * FROM omega_agent_tasks WHERE task_id=?", (task_id,)
            ).fetchone()
        return self._decode(row)

    def claim_next(self) -> dict[str, Any] | None:
        with self._lock, self._connection:
            self._connection.execute("BEGIN IMMEDIATE")
            row = self._connection.execute(
                """SELECT task_id FROM omega_agent_tasks WHERE state='queued' AND cancel_requested=0
                   ORDER BY created_at, task_id LIMIT 1"""
            ).fetchone()
            if row is None:
                return None
            token = str(uuid4())
            cursor = self._connection.execute(
                """UPDATE omega_agent_tasks SET state='running',
                   claimed_at=strftime('%Y-%m-%dT%H:%M:%fZ', 'now'),
                   claim_token=?, updated_at=strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
                   WHERE task_id=? AND state='queued' AND cancel_requested=0""",
                (token, row["task_id"]),
            )
            if cursor.rowcount != 1:
                return None
            claimed = self._connection.execute(
                "SELECT * FROM omega_agent_tasks WHERE task_id=?", (row["task_id"],)
            ).fetchone()
            result = dict(claimed)
        result["result"] = json.loads(result["result"]) if result["result"] is not None else None
        return result

    def renew_lease(self, task_id: str, claim_token: str) -> bool:
        if not task_id or not claim_token:
            raise ValueError("task_id and claim_token are required")
        with self._lock, self._connection:
            cursor = self._connection.execute(
                """UPDATE omega_agent_tasks
                   SET claimed_at=strftime('%Y-%m-%dT%H:%M:%fZ', 'now'),
                       updated_at=strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
                   WHERE task_id=? AND state='running' AND claim_token=?""",
                (task_id, claim_token),
            )
        return cursor.rowcount == 1

    def finish_task(
        self, task_id: str, claim_token: str, state: str,
        *, result: Any = None, error: str | None = None,
    ) -> dict[str, Any] | None:
        if state not in {"succeeded", "failed", "cancelled"}:
            raise ValueError("terminal task state must be succeeded, failed or cancelled")
        if not claim_token:
            raise ValueError("claim_token is required")
        encoded = (
            json.dumps(result, sort_keys=True, separators=(",", ":"), allow_nan=False)
            if result is not None else None
        )
        if encoded is not None and len(encoded.encode("utf-8")) > _MAX_RESULT_BYTES:
            raise ValueError("agent task result exceeds 1 MiB")
        with self._lock, self._connection:
            current = self._connection.execute("SELECT cancel_requested FROM omega_agent_tasks WHERE task_id=? AND state='running' AND claim_token=?", (task_id, claim_token)).fetchone()
            if current is None:
                return None
            if bool(current["cancel_requested"]):
                state, encoded, error = "cancelled", None, "Cancellation requested; handler reached completion boundary"
            cursor = self._connection.execute(
                """UPDATE omega_agent_tasks SET state=?, result=?, error=?, claimed_at=NULL, claim_token=NULL,
                   updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE task_id=? AND state='running' AND claim_token=?""",
                (state, encoded, error, task_id, claim_token),
            )
            if cursor.rowcount != 1:
                return None
            row = self._connection.execute(
                "SELECT * FROM omega_agent_tasks WHERE task_id=?", (task_id,)
            ).fetchone()
        return self._decode(row)

    def retry_task(self, task_id: str) -> dict[str, Any]:
        """Requeue a failed task with a fresh fenced lease on its next claim."""
        with self._lock, self._connection:
            cursor = self._connection.execute(
                """UPDATE omega_agent_tasks SET state='queued', result=NULL, error=NULL,
                   claimed_at=NULL, claim_token=NULL, cancel_requested=0, attempt_count=attempt_count+1,
                   updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')
                   WHERE task_id=? AND state='failed' AND attempt_count < 5""", (task_id,)
            )
            if cursor.rowcount != 1:
                raise ValueError("Task is not failed or retry limit reached")
        return self.get_task(task_id)

    def request_cancel(self, task_id: str) -> dict[str, Any]:
        """Cancel queued work immediately or fence a running task at completion."""
        with self._lock, self._connection:
            self._connection.execute(
                """UPDATE omega_agent_tasks SET
                   state=CASE WHEN state='queued' THEN 'cancelled' ELSE state END,
                   error=CASE WHEN state='queued' THEN 'Cancelled before execution' ELSE error END,
                   cancel_requested=1, updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')
                   WHERE task_id=? AND state IN ('queued','running')""", (task_id,)
            )
        task = self.get_task(task_id)
        if task is None:
            raise KeyError("Agent task not found")
        return task
    def recover_stale_tasks(self, stale_after_seconds: int = 900) -> int:
        if not isinstance(stale_after_seconds, int) or not 1 <= stale_after_seconds <= 604800:
            raise ValueError("stale_after_seconds must be between 1 and 604800")
        cutoff = f"-{stale_after_seconds} seconds"
        with self._lock, self._connection:
            self._connection.execute("BEGIN IMMEDIATE")
            cursor = self._connection.execute(
                """UPDATE omega_agent_tasks SET
                   state=CASE WHEN cancel_requested=1 THEN 'cancelled' ELSE 'queued' END,
                   error=CASE WHEN cancel_requested=1 THEN 'Cancelled after worker lease expired' ELSE error END,
                   claimed_at=NULL, claim_token=NULL,
                   updated_at=strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
                   WHERE state='running' AND
                   (claimed_at IS NULL OR claimed_at < strftime('%Y-%m-%dT%H:%M:%fZ', 'now', ?))""",
                (cutoff,),
            )
        return cursor.rowcount


    def queued_agent_ids(self) -> set[str]:
        with self._lock:
            rows = self._connection.execute(
                "SELECT DISTINCT agent_id FROM omega_agent_tasks WHERE state='queued'"
            ).fetchall()
        return {str(row["agent_id"]) for row in rows}

    def count_queued(self) -> int:
        with self._lock:
            row = self._connection.execute(
                "SELECT COUNT(*) AS count FROM omega_agent_tasks WHERE state='queued'"
            ).fetchone()
        return int(row["count"])


    def counts_by_state(self) -> dict[str, int]:
        with self._lock:
            rows = self._connection.execute(
                "SELECT state, COUNT(*) AS count FROM omega_agent_tasks GROUP BY state"
            ).fetchall()
        return {str(row["state"]): int(row["count"]) for row in rows}

    def get_task(self, task_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._connection.execute(
                "SELECT * FROM omega_agent_tasks WHERE task_id=?", (task_id,)
            ).fetchone()
        return self._decode(row) if row is not None else None

    def list_tasks(self, limit: int = 100) -> list[dict[str, Any]]:
        if not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500")
        with self._lock:
            rows = self._connection.execute(
                """SELECT * FROM omega_agent_tasks
                   ORDER BY created_at DESC, task_id DESC LIMIT ?""",
                (limit,),
            ).fetchall()
        return [self._decode(row) for row in rows]

    def close(self) -> None:
        with self._lock:
            self._connection.close()
