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
                    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
                    owner_user_id TEXT
                )
            """)
            columns = {row["name"] for row in connection.execute("PRAGMA table_info(tasks)")}
            for name, declaration in (("result", "TEXT"), ("error", "TEXT"), ("updated_at", "TEXT"), ("tenant_id", "TEXT"), ("owner_user_id", "TEXT")):
                if name not in columns:
                    connection.execute(f"ALTER TABLE tasks ADD COLUMN {name} {declaration}")

    def create_task(
        self, *, prompt: str, provider: str, model: str,
        tenant_id: str | None = None, owner_user_id: str | None = None,
    ) -> dict[str, Any]:
        task_id = str(uuid4())
        with self._lock, self._connect() as connection:
            connection.execute(
                """INSERT INTO tasks
                   (task_id, prompt, provider, model, status, tenant_id, owner_user_id)
                   VALUES (?, ?, ?, ?, 'queued', ?, ?)""",
                (task_id, prompt, provider, model, tenant_id, owner_user_id),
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
                """UPDATE tasks SET status = 'running',
                   updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
                   WHERE task_id = ? AND status = 'queued'""",
                (row["task_id"],),
            )
            if claimed.rowcount != 1:
                return None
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
            row = connection.execute("SELECT * FROM tasks WHERE task_id = ?", (task_id,)).fetchone()
        return dict(row)

    def list_tasks(
        self, limit: int = 50, *, tenant_id: str | None = None,
        owner_user_id: str | None = None,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        parameters: list[Any] = []
        if tenant_id is not None:
            clauses.append("tenant_id = ?")
            parameters.append(tenant_id)
        if owner_user_id is not None:
            clauses.append("owner_user_id = ?")
            parameters.append(owner_user_id)
        where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        parameters.append(limit)
        with self._lock, self._connect() as connection:
            rows = connection.execute(
                f"SELECT * FROM tasks{where} ORDER BY created_at DESC, task_id DESC LIMIT ?",
                parameters,
            ).fetchall()
        return [dict(row) for row in rows]

    def get_task(
        self, task_id: str, *, tenant_id: str | None = None,
        owner_user_id: str | None = None,
    ) -> dict[str, Any] | None:
        clauses = ["task_id = ?"]
        parameters: list[Any] = [task_id]
        if tenant_id is not None:
            clauses.append("tenant_id = ?")
            parameters.append(tenant_id)
        if owner_user_id is not None:
            clauses.append("owner_user_id = ?")
            parameters.append(owner_user_id)
        with self._lock, self._connect() as connection:
            row = connection.execute(
                f"SELECT * FROM tasks WHERE {' AND '.join(clauses)}", parameters
            ).fetchone()
        return dict(row) if row else None
