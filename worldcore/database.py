"""Local SQLite persistence for WORLDCORE tasks (standard library only)."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from threading import RLock
from typing import Any
from uuid import uuid4


class TaskStore:
    """Small SQLite repository. No network connection or external database is required."""

    def __init__(self, database_path: str | Path = "data/worldcore.db") -> None:
        self.database_path = str(database_path)
        self._lock = RLock()
        if self.database_path != ":memory:":
            Path(self.database_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=10)
        connection.row_factory = sqlite3.Row
        return connection

    def _initialize(self) -> None:
        with self._lock, self._connect() as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS tasks (
                    task_id TEXT PRIMARY KEY,
                    prompt TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    model TEXT NOT NULL,
                    status TEXT NOT NULL CHECK(status IN ('queued', 'running', 'succeeded', 'failed')),
                    result TEXT,
                    error TEXT,
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
                    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
                )
            """)
            columns = {row["name"] for row in connection.execute("PRAGMA table_info(tasks)")}
            for name, declaration in (("result", "TEXT"), ("error", "TEXT"), ("updated_at", "TEXT"), ("tenant_id", "TEXT"), ("claimed_at", "TEXT"), ("claim_token", "TEXT"), ("priority", "INTEGER NOT NULL DEFAULT 0")):
                if name not in columns:
                    connection.execute(f"ALTER TABLE tasks ADD COLUMN {name} {declaration}")
            connection.execute("""
                CREATE TABLE IF NOT EXISTS task_dependencies (
                    task_id TEXT NOT NULL,
                    depends_on_task_id TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
                    PRIMARY KEY(task_id, depends_on_task_id),
                    CHECK(task_id != depends_on_task_id)
                )
            """)
            connection.execute("CREATE INDEX IF NOT EXISTS idx_tasks_priority_queue ON tasks(status, priority DESC, created_at)")

    def create_task(
        self, *, prompt: str, provider: str, model: str, tenant_id: str | None = None,
        priority: int = 0, depends_on: list[str] | None = None,
    ) -> dict[str, Any]:
        if isinstance(priority, bool) or not isinstance(priority, int) or not -100 <= priority <= 100:
            raise ValueError("priority must be an integer between -100 and 100")
        dependencies = list(depends_on or [])
        if len(dependencies) > 50 or any(not isinstance(item, str) or not item.strip() for item in dependencies):
            raise ValueError("depends_on must contain at most 50 non-empty task IDs")
        if len(set(dependencies)) != len(dependencies):
            raise ValueError("depends_on task IDs must be unique")
        task_id = str(uuid4())
        with self._lock, self._connect() as connection:
            if dependencies:
                placeholders = ",".join("?" for _ in dependencies)
                rows = connection.execute(
                    f"SELECT task_id, tenant_id FROM tasks WHERE task_id IN ({placeholders})",
                    tuple(dependencies),
                ).fetchall()
                if len(rows) != len(dependencies):
                    raise ValueError("every dependency must reference an existing task")
                if any(row["tenant_id"] != tenant_id for row in rows):
                    raise ValueError("task dependencies must belong to the same tenant")
            connection.execute(
                "INSERT INTO tasks(task_id, prompt, provider, model, status, tenant_id, priority) VALUES (?, ?, ?, ?, 'queued', ?, ?)",
                (task_id, prompt, provider, model, tenant_id, priority),
            )
            for dependency_id in dependencies:
                connection.execute(
                    "INSERT INTO task_dependencies(task_id, depends_on_task_id) VALUES (?, ?)",
                    (task_id, dependency_id),
                )
            row = connection.execute("SELECT * FROM tasks WHERE task_id = ?", (task_id,)).fetchone()
        task = dict(row)
        task.pop("claim_token", None)
        return task

    def set_task_priority(self, task_id: str, priority: int, *, tenant_id: str) -> dict[str, Any] | None:
        if isinstance(priority, bool) or not isinstance(priority, int) or not -100 <= priority <= 100:
            raise ValueError("priority must be an integer between -100 and 100")
        if not isinstance(tenant_id, str) or not tenant_id.strip():
            raise ValueError("tenant_id is required")
        with self._lock, self._connect() as connection:
            cursor = connection.execute(
                """UPDATE tasks SET priority=?, updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')
                   WHERE task_id=? AND tenant_id=? AND status='queued'""",
                (priority, task_id, tenant_id),
            )
            if cursor.rowcount != 1:
                return None
            row = connection.execute(
                "SELECT * FROM tasks WHERE task_id=? AND tenant_id=?", (task_id, tenant_id)
            ).fetchone()
        task = dict(row)
        task.pop("claim_token", None)
        return task

    def add_task_dependency(self, task_id: str, depends_on_task_id: str, *, tenant_id: str) -> bool:
        if not all(isinstance(value, str) and value.strip() for value in (task_id, depends_on_task_id, tenant_id)):
            raise ValueError("task IDs and tenant_id are required")
        if task_id == depends_on_task_id:
            raise ValueError("a task cannot depend on itself")
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            rows = connection.execute(
                "SELECT task_id, tenant_id, status FROM tasks WHERE task_id IN (?, ?)",
                (task_id, depends_on_task_id),
            ).fetchall()
            if len(rows) != 2 or any(row["tenant_id"] != tenant_id for row in rows):
                raise KeyError("Task not found in tenant")
            task = next(row for row in rows if row["task_id"] == task_id)
            if task["status"] != "queued":
                raise ValueError("dependencies can only be changed while a task is queued")
            cycle = connection.execute(
                """WITH RECURSIVE chain(task_id) AS (
                       SELECT depends_on_task_id FROM task_dependencies WHERE task_id=?
                       UNION
                       SELECT dependency.depends_on_task_id
                       FROM task_dependencies AS dependency
                       JOIN chain ON dependency.task_id=chain.task_id
                   )
                   SELECT 1 FROM chain WHERE task_id=? LIMIT 1""",
                (depends_on_task_id, task_id),
            ).fetchone()
            if cycle is not None:
                raise ValueError("task dependency would create a cycle")
            try:
                connection.execute(
                    "INSERT INTO task_dependencies(task_id, depends_on_task_id) VALUES (?, ?)",
                    (task_id, depends_on_task_id),
                )
            except sqlite3.IntegrityError as exc:
                raise ValueError("task dependency already exists") from exc
        return True

    def list_task_dependencies(self, task_id: str, *, tenant_id: str) -> list[dict[str, Any]] | None:
        with self._lock, self._connect() as connection:
            owner = connection.execute(
                "SELECT task_id FROM tasks WHERE task_id=? AND tenant_id=?", (task_id, tenant_id)
            ).fetchone()
            if owner is None:
                return None
            rows = connection.execute(
                """SELECT dependency.task_id, dependency.status, dependency.priority
                   FROM task_dependencies AS edge
                   JOIN tasks AS dependency ON dependency.task_id=edge.depends_on_task_id
                   WHERE edge.task_id=? ORDER BY dependency.created_at, dependency.task_id""",
                (task_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    def claim_task(
        self, task_id: str | None = None, *, tenant_id: str | None = None
    ) -> dict[str, Any] | None:
        """Atomically claim one queued task, optionally constrained to a tenant."""
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            conditions = ["task.status = 'queued'"]
            parameters: list[Any] = []
            if task_id is not None:
                conditions.append("task.task_id = ?")
                parameters.append(task_id)
            if tenant_id is not None:
                conditions.append("task.tenant_id = ?")
                parameters.append(tenant_id)
            conditions.append("""NOT EXISTS (
                SELECT 1 FROM task_dependencies AS edge
                JOIN tasks AS dependency ON dependency.task_id=edge.depends_on_task_id
                WHERE edge.task_id=task.task_id AND dependency.status != 'succeeded'
            )""")
            row = connection.execute(
                "SELECT task.task_id FROM tasks AS task WHERE "
                + " AND ".join(conditions)
                + " ORDER BY task.priority DESC, task.created_at, task.task_id LIMIT 1",
                tuple(parameters),
            ).fetchone()
            if row is None:
                return None
            claim_token = str(uuid4())
            claimed = connection.execute(
                """UPDATE tasks SET status = 'running', claimed_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now'),
                   claim_token = ?, updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
                   WHERE task_id = ? AND status = 'queued'""",
                (claim_token, row["task_id"]),
            )
            if claimed.rowcount != 1:
                return None
            task = connection.execute(
                "SELECT * FROM tasks WHERE task_id = ?", (row["task_id"],)
            ).fetchone()
        return dict(task)

    def set_task_state(
        self, task_id: str, status: str, *, result: str | None = None,
        error: str | None = None, claim_token: str,
    ) -> dict[str, Any] | None:
        transitions = {"succeeded": "running", "failed": "running"}
        if status not in transitions:
            raise ValueError("Only succeeded or failed are valid completion states")
        if not isinstance(claim_token, str) or not claim_token:
            raise ValueError("A valid claim_token is required to complete a task")
        expected = transitions[status]
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            current = connection.execute(
                "SELECT status, claim_token FROM tasks WHERE task_id = ?", (task_id,)
            ).fetchone()
            if current is None:
                return None
            if current["status"] == "queued":
                raise ValueError("A queued task must be claimed before completion")
            if current["status"] != expected:
                return None
            if current["claim_token"] != claim_token:
                return None
            cursor = connection.execute(
                """UPDATE tasks SET status = ?, result = ?, error = ?, claimed_at = NULL,
                   claim_token = NULL, updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
                   WHERE task_id = ? AND status = ? AND claim_token = ?""",
                (status, result, error, task_id, expected, claim_token),
            )
            if cursor.rowcount != 1:
                return None
            row = connection.execute("SELECT * FROM tasks WHERE task_id = ?", (task_id,)).fetchone()
        return dict(row)



    def renew_task_lease(
        self, task_id: str, claim_token: str, *, tenant_id: str | None = None
    ) -> bool:
        """Extend a running task lease only for its current fencing token."""
        if not task_id or not claim_token:
            raise ValueError("task_id and claim_token are required")
        query = """UPDATE tasks SET claimed_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now'),
                   updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
                   WHERE task_id = ? AND status = 'running' AND claim_token = ?"""
        parameters: list[Any] = [task_id, claim_token]
        if tenant_id is not None:
            query += " AND tenant_id = ?"
            parameters.append(tenant_id)
        with self._lock, self._connect() as connection:
            cursor = connection.execute(query, tuple(parameters))
        return cursor.rowcount == 1


    def recover_stale_tasks(
        self, stale_after_seconds: int = 900, *, tenant_id: str | None = None
    ) -> int:
        """Requeue expired worker leases, optionally limited to one tenant."""
        if not isinstance(stale_after_seconds, int) or not 1 <= stale_after_seconds <= 604800:
            raise ValueError("stale_after_seconds must be between 1 and 604800")
        cutoff = f"-{stale_after_seconds} seconds"
        query = """UPDATE tasks SET status = 'queued', claimed_at = NULL, claim_token = NULL,
                   updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
                   WHERE status = 'running'
                     AND (
                         claimed_at IS NULL
                         OR claimed_at < strftime('%Y-%m-%dT%H:%M:%fZ', 'now', ?)
                     )"""
        parameters: list[Any] = [cutoff]
        if tenant_id is not None:
            query += " AND tenant_id = ?"
            parameters.append(tenant_id)
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            cursor = connection.execute(query, tuple(parameters))
        return cursor.rowcount


    def retry_failed_task(self, task_id: str, *, tenant_id: str) -> dict[str, Any] | None:
        """Explicitly requeue one failed task owned by a tenant."""
        if not isinstance(tenant_id, str) or not tenant_id.strip():
            raise ValueError("tenant_id is required")
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT status FROM tasks WHERE task_id=? AND tenant_id=?",
                (task_id, tenant_id),
            ).fetchone()
            if row is None:
                return None
            if row["status"] != "failed":
                raise ValueError("only failed tasks can be retried")
            dependencies = connection.execute(
                """SELECT dependency.status FROM task_dependencies AS edge
                   JOIN tasks AS dependency ON dependency.task_id=edge.depends_on_task_id
                   WHERE edge.task_id=?""",
                (task_id,),
            ).fetchall()
            if any(item["status"] != "succeeded" for item in dependencies):
                raise ValueError("task dependencies are not complete")
            connection.execute(
                """UPDATE tasks SET status='queued', error=NULL, result=NULL,
                   claimed_at=NULL, claim_token=NULL,
                   updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')
                   WHERE task_id=? AND tenant_id=? AND status='failed'""",
                (task_id, tenant_id),
            )
            updated = connection.execute(
                "SELECT * FROM tasks WHERE task_id=? AND tenant_id=?",
                (task_id, tenant_id),
            ).fetchone()
        task = dict(updated)
        task.pop("claim_token", None)
        return task

    def list_tasks(self, limit: int = 50, *, tenant_id: str | None = None) -> list[dict[str, Any]]:
        with self._lock, self._connect() as connection:
            if tenant_id is None:
                rows = connection.execute("SELECT * FROM tasks ORDER BY created_at DESC, task_id DESC LIMIT ?", (limit,)).fetchall()
            else:
                rows = connection.execute("SELECT * FROM tasks WHERE tenant_id = ? ORDER BY created_at DESC, task_id DESC LIMIT ?", (tenant_id, limit)).fetchall()
        tasks = [dict(row) for row in rows]
        for task in tasks:
            task.pop("claim_token", None)
        return tasks

    def get_task(self, task_id: str, *, tenant_id: str | None = None) -> dict[str, Any] | None:
        with self._lock, self._connect() as connection:
            if tenant_id is None:
                row = connection.execute("SELECT * FROM tasks WHERE task_id = ?", (task_id,)).fetchone()
            else:
                row = connection.execute("SELECT * FROM tasks WHERE task_id = ? AND tenant_id = ?", (task_id, tenant_id)).fetchone()
        if row is None:
            return None
        task = dict(row)
        task.pop("claim_token", None)
        return task
