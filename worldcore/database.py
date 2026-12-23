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
                    owner_id TEXT
                )
            """)
            columns = {row["name"] for row in connection.execute("PRAGMA table_info(tasks)")}
            for name, declaration in (
                ("result", "TEXT"), ("error", "TEXT"), ("updated_at", "TEXT"),
                ("tenant_id", "TEXT"), ("owner_id", "TEXT"),
            ):
                if name not in columns:
                    connection.execute(f"ALTER TABLE tasks ADD COLUMN {name} {declaration}")

    def create_task(
        self, *, prompt: str, provider: str, model: str,
        tenant_id: str | None = None, owner_id: str | None = None,
    ) -> dict[str, Any]:
        task_id = str(uuid4())
        with self._lock, self._connect() as connection:
            connection.execute(
                "INSERT INTO tasks(task_id, prompt, provider, model, status, tenant_id, owner_id) "
                "VALUES (?, ?, ?, ?, 'queued', ?, ?)",
                (task_id, prompt, provider, model, tenant_id, owner_id),
            )
            row = connection.execute("SELECT * FROM tasks WHERE task_id = ?", (task_id,)).fetchone()
        return dict(row)

    def claim_task(
        self, task_id: str | None = None, *,
        owner_id: str | None = None, tenant_id: str | None = None,
    ) -> dict[str, Any] | None:
        """Atomically claim one queued task, optionally by ID."""
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            clauses = ["status = 'queued'"]
            parameters: list[object] = []
            if task_id is not None:
                clauses.append("task_id = ?")
                parameters.append(task_id)
            if owner_id is not None:
                clauses.append("owner_id = ?")
                parameters.append(owner_id)
            if tenant_id is not None:
                clauses.append("tenant_id = ?")
                parameters.append(tenant_id)
            row = connection.execute(
                "SELECT task_id FROM tasks WHERE " + " AND ".join(clauses) +
                " ORDER BY created_at, task_id LIMIT 1",
                parameters,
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
        owner_id: str | None = None,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        parameters: list[object] = []
        if tenant_id is not None:
            clauses.append("tenant_id = ?")
            parameters.append(tenant_id)
        elif owner_id is not None:
            clauses.append("owner_id = ? AND tenant_id IS NULL")
            parameters.append(owner_id)
        query = "SELECT * FROM tasks"
        if clauses:
            query += " WHERE " + " AND ".join(clauses)
        query += " ORDER BY created_at DESC, task_id DESC LIMIT ?"
        parameters.append(limit)
        with self._lock, self._connect() as connection:
            rows = connection.execute(query, parameters).fetchall()
        return [dict(row) for row in rows]

    def get_task(
        self, task_id: str, *, tenant_id: str | None = None,
        owner_id: str | None = None,
    ) -> dict[str, Any] | None:
        clauses = ["task_id = ?"]
        parameters: list[object] = [task_id]
        if tenant_id is not None:
            clauses.append("tenant_id = ?")
            parameters.append(tenant_id)
        elif owner_id is not None:
            clauses.append("owner_id = ? AND tenant_id IS NULL")
            parameters.append(owner_id)
        with self._lock, self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM tasks WHERE " + " AND ".join(clauses), parameters
            ).fetchone()
        return dict(row) if row else None
