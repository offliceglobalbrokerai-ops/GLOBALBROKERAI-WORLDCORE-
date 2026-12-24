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
            for name, declaration in (("result", "TEXT"), ("error", "TEXT"), ("updated_at", "TEXT"), ("tenant_id", "TEXT"), ("mission_contract_id", "TEXT"), ("impact_approval_id", "TEXT"), ("attempt_count", "INTEGER NOT NULL DEFAULT 0")):
                if name not in columns:
                    connection.execute(f"ALTER TABLE tasks ADD COLUMN {name} {declaration}")
            connection.execute("""
                CREATE TABLE IF NOT EXISTS task_attempts (
                    attempt_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    task_id TEXT NOT NULL,
                    attempt_number INTEGER NOT NULL,
                    status TEXT NOT NULL CHECK(status IN ('running', 'succeeded', 'failed')),
                    started_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
                    finished_at TEXT,
                    error TEXT,
                    UNIQUE(task_id, attempt_number),
                    FOREIGN KEY(task_id) REFERENCES tasks(task_id)
                )
            """)

    def create_task(self, *, prompt: str, provider: str, model: str, tenant_id: str | None = None, mission_contract_id: str | None = None, impact_approval_id: str | None = None) -> dict[str, Any]:
        task_id = str(uuid4())
        with self._lock, self._connect() as connection:
            connection.execute(
                "INSERT INTO tasks(task_id, prompt, provider, model, status, tenant_id, mission_contract_id, impact_approval_id) VALUES (?, ?, ?, ?, 'queued', ?, ?, ?)",
                (task_id, prompt, provider, model, tenant_id, mission_contract_id, impact_approval_id),
            )
            row = connection.execute("SELECT * FROM tasks WHERE task_id = ?", (task_id,)).fetchone()
        return dict(row)

    def claim_task(self, task_id: str | None = None) -> dict[str, Any] | None:
        """Atomically claim one queued task, optionally by ID."""
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            if task_id is None:
                row = connection.execute(
                    "SELECT task_id FROM tasks WHERE status = 'queued' "
                    "ORDER BY created_at, task_id LIMIT 1"
                ).fetchone()
            else:
                row = connection.execute(
                    "SELECT task_id FROM tasks WHERE task_id = ? AND status = 'queued'",
                    (task_id,),
                ).fetchone()
            if row is None:
                return None
            claimed = connection.execute(
                """UPDATE tasks SET status = 'running', attempt_count = attempt_count + 1,
                   updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
                   WHERE task_id = ? AND status = 'queued'""",
                (row["task_id"],),
            )
            if claimed.rowcount != 1:
                return None
            attempt = connection.execute(
                "SELECT attempt_count FROM tasks WHERE task_id = ?", (row["task_id"],)
            ).fetchone()
            connection.execute(
                "INSERT INTO task_attempts(task_id, attempt_number, status) VALUES (?, ?, 'running')",
                (row["task_id"], attempt["attempt_count"]),
            )
            task = connection.execute(
                "SELECT * FROM tasks WHERE task_id = ?", (row["task_id"],)
            ).fetchone()
        return dict(task)

    def set_task_state(
        self, task_id: str, status: str, *, result: str | None = None, error: str | None = None
    ) -> dict[str, Any] | None:
        transitions = {"succeeded": "running", "failed": "running"}
        if status not in transitions:
            raise ValueError("Only succeeded or failed are valid completion states")
        expected = transitions[status]
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            current = connection.execute(
                "SELECT status FROM tasks WHERE task_id = ?", (task_id,)
            ).fetchone()
            if current is None:
                return None
            if current["status"] == "queued":
                raise ValueError("A queued task must be claimed before completion")
            if current["status"] != expected:
                return None
            cursor = connection.execute(
                """UPDATE tasks SET status = ?, result = ?, error = ?,
                   updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
                   WHERE task_id = ? AND status = ?""",
                (status, result, error, task_id, expected),
            )
            if cursor.rowcount != 1:
                return None
            connection.execute(
                """UPDATE task_attempts SET status = ?, error = ?,
                   finished_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
                   WHERE task_id = ? AND attempt_number = (
                       SELECT attempt_count FROM tasks WHERE task_id = ?
                   ) AND status = 'running'""",
                (status, error, task_id, task_id),
            )
            row = connection.execute("SELECT * FROM tasks WHERE task_id = ?", (task_id,)).fetchone()
        return dict(row)

    def release_task_claim(self, task_id: str) -> bool:
        """Return a policy-denied claim to queued without counting an execution attempt."""
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT attempt_count FROM tasks WHERE task_id=? AND status='running'",
                (task_id,),
            ).fetchone()
            if row is None:
                return False
            released = connection.execute(
                """UPDATE tasks SET status='queued', attempt_count=MAX(0, attempt_count - 1),
                   updated_at=strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
                   WHERE task_id=? AND status='running'""",
                (task_id,),
            )
            if released.rowcount != 1:
                return False
            connection.execute(
                "DELETE FROM task_attempts WHERE task_id=? AND attempt_number=? AND status='running'",
                (task_id, row["attempt_count"]),
            )
        return True

    def retry_failed_task(
        self, task_id: str, *, impact_approval_id: str | None = None,
        tenant_id: str | None = None,
    ) -> dict[str, Any] | None:
        """Requeue a failed task without changing its identity or replaying approval."""
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            if tenant_id is None:
                row = connection.execute(
                    "SELECT * FROM tasks WHERE task_id = ? AND tenant_id IS NULL",
                    (task_id,),
                ).fetchone()
            else:
                row = connection.execute(
                    "SELECT * FROM tasks WHERE task_id = ? AND tenant_id = ?",
                    (task_id, tenant_id),
                ).fetchone()
            if row is None or row["status"] != "failed":
                return None
            if impact_approval_id and impact_approval_id == row["impact_approval_id"]:
                raise ValueError("A consumed Impact Preview approval cannot be reused for retry")
            changed = connection.execute(
                """UPDATE tasks SET status='queued', result=NULL, error=NULL,
                   impact_approval_id=?, updated_at=strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
                   WHERE task_id=? AND status='failed'""",
                (impact_approval_id, task_id),
            )
            if changed.rowcount != 1:
                return None
            updated = connection.execute(
                "SELECT * FROM tasks WHERE task_id = ?", (task_id,)
            ).fetchone()
        return dict(updated)

    def list_task_attempts(self, task_id: str) -> list[dict[str, Any]]:
        with self._lock, self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM task_attempts WHERE task_id=? ORDER BY attempt_number",
                (task_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    def list_tasks(self, limit: int = 50, *, tenant_id: str | None = None) -> list[dict[str, Any]]:
        with self._lock, self._connect() as connection:
            if tenant_id is None:
                rows = connection.execute("SELECT * FROM tasks ORDER BY created_at DESC, task_id DESC LIMIT ?", (limit,)).fetchall()
            else:
                rows = connection.execute("SELECT * FROM tasks WHERE tenant_id = ? ORDER BY created_at DESC, task_id DESC LIMIT ?", (tenant_id, limit)).fetchall()
        return [dict(row) for row in rows]

    def get_task(self, task_id: str, *, tenant_id: str | None = None) -> dict[str, Any] | None:
        with self._lock, self._connect() as connection:
            if tenant_id is None:
                row = connection.execute("SELECT * FROM tasks WHERE task_id = ?", (task_id,)).fetchone()
            else:
                row = connection.execute("SELECT * FROM tasks WHERE task_id = ? AND tenant_id = ?", (task_id, tenant_id)).fetchone()
        return dict(row) if row else None
