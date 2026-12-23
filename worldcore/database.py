"""Local SQLite persistence for WORLDCORE tasks (standard library only)."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from threading import RLock
from typing import Any
from uuid import uuid4


class TaskStore:
    """Small SQLite repository. No network connection or external database is required."""

    def __init__(self, database_path: str | Path = "data/worldcore.db") -> None:
        self.database_path = str(database_path)
        self._lock = RLock()
        self._memory_connection: sqlite3.Connection | None = None
        if self.database_path == ":memory:":
            self._memory_connection = sqlite3.connect(
                ":memory:", timeout=10, check_same_thread=False
            )
        else:
            Path(self.database_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    @contextmanager
    def _connect(self):
        """Reuse one in-memory database and close file-backed connections reliably."""
        connection = self._memory_connection
        owns_connection = connection is None
        if connection is None:
            connection = sqlite3.connect(self.database_path, timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout = 10000")
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            if owns_connection:
                connection.close()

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
            for name, declaration in (("result", "TEXT"), ("error", "TEXT"), ("updated_at", "TEXT"), ("tenant_id", "TEXT"), ("claimed_at", "TEXT"), ("claim_token", "TEXT")):
                if name not in columns:
                    connection.execute(f"ALTER TABLE tasks ADD COLUMN {name} {declaration}")

    def create_task(self, *, prompt: str, provider: str, model: str, tenant_id: str | None = None) -> dict[str, Any]:
        task_id = str(uuid4())
        with self._lock, self._connect() as connection:
            connection.execute(
                "INSERT INTO tasks(task_id, prompt, provider, model, status, tenant_id) VALUES (?, ?, ?, ?, 'queued', ?)",
                (task_id, prompt, provider, model, tenant_id),
            )
            row = connection.execute("SELECT * FROM tasks WHERE task_id = ?", (task_id,)).fetchone()
        task = dict(row)
        task.pop("claim_token", None)
        return task

    def claim_task(
        self, task_id: str | None = None, *, tenant_id: str | None = None
    ) -> dict[str, Any] | None:
        """Atomically claim one queued task, optionally constrained to a tenant."""
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            if task_id is None and tenant_id is None:
                # The shared worker queue must never consume organization-owned work.
                row = connection.execute(
                    "SELECT task_id FROM tasks WHERE status = 'queued' AND tenant_id IS NULL "
                    "ORDER BY created_at, task_id LIMIT 1"
                ).fetchone()
            elif task_id is None:
                row = connection.execute(
                    "SELECT task_id FROM tasks WHERE status = 'queued' AND tenant_id = ? "
                    "ORDER BY created_at, task_id LIMIT 1",
                    (tenant_id,),
                ).fetchone()
            elif tenant_id is None:
                # An unscoped claim is restricted to personal tasks, never any tenant.
                row = connection.execute(
                    "SELECT task_id FROM tasks WHERE task_id = ? AND status = 'queued' AND tenant_id IS NULL",
                    (task_id,),
                ).fetchone()
            else:
                row = connection.execute(
                    "SELECT task_id FROM tasks WHERE task_id = ? AND status = 'queued' AND tenant_id = ?",
                    (task_id, tenant_id),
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
        lease_timeout_seconds: int = 900,
    ) -> dict[str, Any] | None:
        transitions = {"succeeded": "running", "failed": "running"}
        if status not in transitions:
            raise ValueError("Only succeeded or failed are valid completion states")
        if not isinstance(claim_token, str) or not claim_token:
            raise ValueError("A valid claim_token is required to complete a task")
        if type(lease_timeout_seconds) is not int or not 1 <= lease_timeout_seconds <= 604800:
            raise ValueError("lease_timeout_seconds must be between 1 and 604800")
        expected = transitions[status]
        cutoff = f"-{lease_timeout_seconds} seconds"
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            current = connection.execute(
                "SELECT status, claim_token, claimed_at FROM tasks WHERE task_id = ?",
                (task_id,),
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
                   WHERE task_id = ? AND status = ? AND claim_token = ?
                   AND claimed_at IS NOT NULL
                   AND claimed_at >= strftime('%Y-%m-%dT%H:%M:%fZ', 'now', ?)""",
                (status, result, error, task_id, expected, claim_token, cutoff),
            )
            if cursor.rowcount != 1:
                return None
            row = connection.execute("SELECT * FROM tasks WHERE task_id = ?", (task_id,)).fetchone()
        return dict(row)



    def renew_task_lease(
        self, task_id: str, claim_token: str, *, lease_timeout_seconds: int = 900
    ) -> bool:
        """Renew only a live lease still owned by the supplied fencing token.

        The expiry predicate is part of the UPDATE itself, so SQLite serializes
        renewal against stale-lease recovery. An expired worker cannot revive
        its lease merely by winning the race before the recovery process runs.
        """
        if not task_id or not claim_token:
            raise ValueError("task_id and claim_token are required")
        if type(lease_timeout_seconds) is not int or not 1 <= lease_timeout_seconds <= 604800:
            raise ValueError("lease_timeout_seconds must be between 1 and 604800")
        cutoff = f"-{lease_timeout_seconds} seconds"
        with self._lock, self._connect() as connection:
            cursor = connection.execute(
                """UPDATE tasks SET claimed_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now'),
                   updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
                   WHERE task_id = ? AND status = 'running' AND claim_token = ?
                   AND claimed_at IS NOT NULL
                   AND claimed_at >= strftime('%Y-%m-%dT%H:%M:%fZ', 'now', ?)""",
                (task_id, claim_token, cutoff),
            )
        return cursor.rowcount == 1


    def recover_stale_tasks(self, stale_after_seconds: int = 900) -> int:
        """Requeue expired worker leases; claim tokens fence off late workers."""
        if type(stale_after_seconds) is not int or not 1 <= stale_after_seconds <= 604800:
            raise ValueError("stale_after_seconds must be between 1 and 604800")
        cutoff = f"-{stale_after_seconds} seconds"
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            cursor = connection.execute(
                """UPDATE tasks SET status = 'queued', claimed_at = NULL, claim_token = NULL,
                   updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
                   WHERE status = 'running' AND (claimed_at IS NULL OR claimed_at < strftime('%Y-%m-%dT%H:%M:%fZ', 'now', ?))""",
                (cutoff,),
            )
        return cursor.rowcount

    def list_tasks(self, limit: int = 50, *, tenant_id: str | None = None) -> list[dict[str, Any]]:
        if type(limit) is not int or not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500")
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
