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

    @staticmethod
    def _public_task(row: sqlite3.Row | dict[str, Any]) -> dict[str, Any]:
        """Remove the private worker fencing token from API-facing task data."""
        task = dict(row)
        task.pop("lease_token", None)
        return task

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
                    owner_user_id TEXT,
                    attempt_count INTEGER NOT NULL DEFAULT 0,
                    max_attempts INTEGER NOT NULL DEFAULT 3,
                    lease_expires_at TEXT,
                    lease_token TEXT,
                    subfunction_id TEXT
                )
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS task_runs (
                    run_id TEXT PRIMARY KEY,
                    task_id TEXT NOT NULL REFERENCES tasks(task_id),
                    attempt_number INTEGER NOT NULL,
                    status TEXT NOT NULL CHECK(status IN ('running', 'succeeded', 'failed', 'retried', 'abandoned')),
                    provider TEXT NOT NULL,
                    model TEXT NOT NULL,
                    subfunction_id TEXT,
                    result TEXT,
                    error TEXT,
                    started_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
                    ended_at TEXT,
                    lease_token TEXT NOT NULL UNIQUE
                )
            """)
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_task_runs_task_started "
                "ON task_runs(task_id, started_at DESC, run_id DESC)"
            )
            columns = {row["name"] for row in connection.execute("PRAGMA table_info(tasks)")}
            for name, declaration in (
                ("result", "TEXT"), ("error", "TEXT"), ("updated_at", "TEXT"),
                ("tenant_id", "TEXT"), ("owner_user_id", "TEXT"),
                ("attempt_count", "INTEGER NOT NULL DEFAULT 0"),
                ("max_attempts", "INTEGER NOT NULL DEFAULT 3"),
                ("lease_expires_at", "TEXT"), ("lease_token", "TEXT"),
                ("subfunction_id", "TEXT"),
            ):
                if name not in columns:
                    connection.execute(f"ALTER TABLE tasks ADD COLUMN {name} {declaration}")

    def create_task(
        self, *, prompt: str, provider: str, model: str,
        tenant_id: str | None = None, owner_user_id: str | None = None,
        max_attempts: int = 3, subfunction_id: str | None = None,
    ) -> dict[str, Any]:
        if not 1 <= max_attempts <= 10:
            raise ValueError("max_attempts must be between 1 and 10")
        task_id = str(uuid4())
        with self._lock, self._connect() as connection:
            connection.execute(
                """INSERT INTO tasks
                   (task_id, prompt, provider, model, status, tenant_id, owner_user_id, max_attempts, subfunction_id)
                   VALUES (?, ?, ?, ?, 'queued', ?, ?, ?, ?)""",
                (task_id, prompt, provider, model, tenant_id, owner_user_id, max_attempts, subfunction_id),
            )
            row = connection.execute("SELECT * FROM tasks WHERE task_id = ?", (task_id,)).fetchone()
        return self._public_task(row)

    def claim_task(
        self, task_id: str | None = None, *, lease_seconds: int = 300
    ) -> dict[str, Any] | None:
        """Recover expired claims and atomically claim one queued task."""
        if not 1 <= lease_seconds <= 86_400:
            raise ValueError("lease_seconds must be between 1 and 86400")
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            now = "strftime('%Y-%m-%dT%H:%M:%fZ', 'now')"
            connection.execute(
                f"""UPDATE task_runs SET status = 'abandoned',
                    error = 'WorkerLeaseExpired',
                    ended_at = {now}
                    WHERE status = 'running' AND task_id IN (
                        SELECT task_id FROM tasks WHERE status = 'running' AND (
                            (lease_expires_at IS NOT NULL AND lease_expires_at <= {now})
                            OR (lease_expires_at IS NULL
                                AND datetime(updated_at, '+300 seconds') <= datetime('now'))
                        )
                    )"""
            )
            connection.execute(
                f"""UPDATE tasks SET
                    status = CASE WHEN attempt_count >= max_attempts THEN 'failed' ELSE 'queued' END,
                    error = CASE WHEN attempt_count >= max_attempts THEN 'WorkerLeaseExpired' ELSE NULL END,
                    lease_expires_at = NULL,
                    lease_token = NULL,
                    updated_at = {now}
                    WHERE status = 'running' AND (
                        (lease_expires_at IS NOT NULL AND lease_expires_at <= {now})
                        OR (lease_expires_at IS NULL
                            AND datetime(updated_at, '+300 seconds') <= datetime('now'))
                    )"""
            )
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
            lease_token = str(uuid4())
            claimed = connection.execute(
                f"""UPDATE tasks SET status = 'running',
                    attempt_count = attempt_count + 1,
                    lease_expires_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now', ?),
                    lease_token = ?,
                    error = NULL,
                    updated_at = {now}
                    WHERE task_id = ? AND status = 'queued'""",
                (f"+{lease_seconds} seconds", lease_token, row["task_id"]),
            )
            if claimed.rowcount != 1:
                return None
            task = connection.execute(
                "SELECT * FROM tasks WHERE task_id = ?", (row["task_id"],)
            ).fetchone()
            connection.execute(
                """INSERT INTO task_runs
                   (run_id, task_id, attempt_number, status, provider, model,
                    subfunction_id, lease_token)
                   VALUES (?, ?, ?, 'running', ?, ?, ?, ?)""",
                (str(uuid4()), task["task_id"], task["attempt_count"],
                 task["provider"], task["model"], task["subfunction_id"], lease_token),
            )
        return dict(task)

    def retry_task(
        self, task_id: str, *, error: str, lease_token: str | None = None
    ) -> dict[str, Any] | None:
        """Requeue a failed transient attempt while the durable attempt budget remains."""
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            updated = connection.execute(
                """UPDATE tasks SET
                    status = CASE WHEN attempt_count < max_attempts THEN 'queued' ELSE 'failed' END,
                    error = ?,
                    lease_expires_at = NULL,
                    lease_token = NULL,
                    updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
                    WHERE task_id = ? AND status = 'running' AND lease_token IS ?""",
                (error, task_id, lease_token),
            )
            if updated.rowcount != 1:
                return None
            row = connection.execute(
                "SELECT * FROM tasks WHERE task_id = ?", (task_id,)
            ).fetchone()
            run_status = "retried" if row and row["status"] == "queued" else "failed"
            connection.execute(
                """UPDATE task_runs SET status = ?, error = ?,
                   ended_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
                   WHERE task_id = ? AND lease_token = ? AND status = 'running'""",
                (run_status, error, task_id, lease_token),
            )
        return self._public_task(row) if row else None

    def set_task_state(
        self, task_id: str, status: str, *, result: str | None = None,
        error: str | None = None, lease_token: str | None = None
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
                   lease_expires_at = NULL, lease_token = NULL,
                   updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
                   WHERE task_id = ? AND status = ? AND lease_token IS ?""",
                (status, result, error, task_id, expected, lease_token),
            )
            if cursor.rowcount != 1:
                return None
            connection.execute(
                """UPDATE task_runs SET status = ?, result = ?, error = ?,
                   ended_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
                   WHERE task_id = ? AND lease_token = ? AND status = 'running'""",
                (status, result, error, task_id, lease_token),
            )
            row = connection.execute("SELECT * FROM tasks WHERE task_id = ?", (task_id,)).fetchone()
        return self._public_task(row)

    def list_task_runs(
        self, task_id: str, *, tenant_id: str | None = None,
        owner_user_id: str | None = None, limit: int = 100,
    ) -> list[dict[str, Any]]:
        if not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500")
        clauses = ["r.task_id = ?"]
        parameters: list[Any] = [task_id]
        if tenant_id is not None:
            clauses.append("t.tenant_id = ?")
            parameters.append(tenant_id)
        if owner_user_id is not None:
            clauses.append("t.owner_user_id = ?")
            parameters.append(owner_user_id)
        parameters.append(limit)
        with self._lock, self._connect() as connection:
            rows = connection.execute(
                f"""SELECT r.run_id, r.task_id, r.attempt_number, r.status,
                           r.provider, r.model, r.subfunction_id, r.result, r.error,
                           r.started_at, r.ended_at
                    FROM task_runs r JOIN tasks t ON t.task_id = r.task_id
                    WHERE {' AND '.join(clauses)}
                    ORDER BY r.attempt_number DESC, r.started_at DESC LIMIT ?""",
                parameters,
            ).fetchall()
        return [dict(row) for row in rows]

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
        return [self._public_task(row) for row in rows]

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
        return self._public_task(row) if row else None
