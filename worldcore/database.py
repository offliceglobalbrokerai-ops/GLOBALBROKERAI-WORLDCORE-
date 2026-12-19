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
                    lease_owner TEXT,
                    lease_until TEXT,
                    attempts INTEGER NOT NULL DEFAULT 0 CHECK(attempts >= 0),
                    max_attempts INTEGER NOT NULL DEFAULT 3 CHECK(max_attempts BETWEEN 1 AND 10)
                )
            """)
            columns = {row["name"] for row in connection.execute("PRAGMA table_info(tasks)")}
            for name, declaration in (
                ("result", "TEXT"), ("error", "TEXT"), ("updated_at", "TEXT"),
                ("tenant_id", "TEXT"), ("lease_owner", "TEXT"), ("lease_until", "TEXT"),
                ("attempts", "INTEGER NOT NULL DEFAULT 0"),
                ("max_attempts", "INTEGER NOT NULL DEFAULT 3"),
            ):
                if name not in columns:
                    connection.execute(f"ALTER TABLE tasks ADD COLUMN {name} {declaration}")
            # Tasks left running by the pre-lease worker are made reclaimable once.
            connection.execute(
                """UPDATE tasks SET attempts=1,
                   lease_until=strftime('%Y-%m-%dT%H:%M:%fZ','now')
                   WHERE status='running' AND lease_until IS NULL AND attempts=0"""
            )

    def create_task(self, *, prompt: str, provider: str, model: str, tenant_id: str | None = None) -> dict[str, Any]:
        task_id = str(uuid4())
        with self._lock, self._connect() as connection:
            connection.execute(
                "INSERT INTO tasks(task_id, prompt, provider, model, status, tenant_id) VALUES (?, ?, ?, ?, 'queued', ?)",
                (task_id, prompt, provider, model, tenant_id),
            )
            row = connection.execute("SELECT * FROM tasks WHERE task_id = ?", (task_id,)).fetchone()
        return dict(row)

    def claim_task(
        self, task_id: str | None = None, *, worker_id: str = "local-worker",
        lease_seconds: int = 900,
    ) -> dict[str, Any] | None:
        """Atomically claim queued work or reclaim a task whose worker lease expired."""
        if not isinstance(worker_id, str) or not worker_id.strip() or worker_id != worker_id.strip() or len(worker_id) > 128:
            raise ValueError("worker_id must be a non-empty canonical string of at most 128 characters")
        if isinstance(lease_seconds, bool) or not isinstance(lease_seconds, int) or not 30 <= lease_seconds <= 3600:
            raise ValueError("lease_seconds must be an integer between 30 and 3600")
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            # An expired final attempt becomes terminal and cannot be reclaimed.
            connection.execute(
                """UPDATE tasks SET status='failed', error='LeaseExpiredMaxAttempts',
                   lease_owner=NULL, lease_until=NULL,
                   updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')
                   WHERE status='running' AND lease_until IS NOT NULL
                     AND lease_until <= strftime('%Y-%m-%dT%H:%M:%fZ','now')
                     AND attempts >= max_attempts"""
            )
            eligible = "status='queued' OR (status='running' AND lease_until IS NOT NULL AND lease_until <= strftime('%Y-%m-%dT%H:%M:%fZ','now') AND attempts < max_attempts)"
            if task_id is None:
                row = connection.execute(
                    f"SELECT task_id FROM tasks WHERE ({eligible}) ORDER BY created_at, task_id LIMIT 1"
                ).fetchone()
            else:
                row = connection.execute(
                    f"SELECT task_id FROM tasks WHERE task_id=? AND ({eligible})",
                    (task_id,),
                ).fetchone()
            if row is None:
                return None
            claimed = connection.execute(
                f"""UPDATE tasks SET status='running', lease_owner=?,
                    lease_until=strftime('%Y-%m-%dT%H:%M:%fZ','now', '+' || ? || ' seconds'),
                    attempts=attempts+1, error=NULL,
                    updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')
                    WHERE task_id=? AND ({eligible})""",
                (worker_id, lease_seconds, row["task_id"]),
            )
            if claimed.rowcount != 1:
                return None
            task = connection.execute(
                "SELECT * FROM tasks WHERE task_id=?", (row["task_id"],)
            ).fetchone()
        return dict(task)

    def renew_task_lease(
        self, task_id: str, *, worker_id: str, lease_seconds: int = 900,
    ) -> dict[str, Any] | None:
        """Extend only the current, unexpired lease owner; stale workers cannot renew."""
        if not isinstance(worker_id, str) or not worker_id.strip() or worker_id != worker_id.strip() or len(worker_id) > 128:
            raise ValueError("worker_id must be a non-empty canonical string of at most 128 characters")
        if isinstance(lease_seconds, bool) or not isinstance(lease_seconds, int) or not 30 <= lease_seconds <= 3600:
            raise ValueError("lease_seconds must be an integer between 30 and 3600")
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            updated = connection.execute(
                """UPDATE tasks SET lease_until=strftime('%Y-%m-%dT%H:%M:%fZ','now', '+' || ? || ' seconds'),
                   updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')
                   WHERE task_id=? AND status='running' AND lease_owner=?
                     AND lease_until > strftime('%Y-%m-%dT%H:%M:%fZ','now')""",
                (lease_seconds, task_id, worker_id),
            )
            if updated.rowcount != 1:
                return None
            row = connection.execute("SELECT * FROM tasks WHERE task_id=?", (task_id,)).fetchone()
        return dict(row) if row else None

    def set_task_state(
        self, task_id: str, status: str, *, result: str | None = None,
        error: str | None = None, worker_id: str | None = None,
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
            if worker_id is not None:
                owner = connection.execute(
                    "SELECT lease_owner, lease_until FROM tasks WHERE task_id=?",
                    (task_id,),
                ).fetchone()
                now = connection.execute(
                    "SELECT strftime('%Y-%m-%dT%H:%M:%fZ','now')"
                ).fetchone()[0]
                if (owner is None or owner["lease_owner"] != worker_id
                        or owner["lease_until"] is None or owner["lease_until"] <= now):
                    return None
            cursor = connection.execute(
                """UPDATE tasks SET status = ?, result = ?, error = ?,
                   lease_owner=NULL, lease_until=NULL,
                   updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
                   WHERE task_id = ? AND status = ?""",
                (status, result, error, task_id, expected),
            )
            if cursor.rowcount != 1:
                return None
            row = connection.execute("SELECT * FROM tasks WHERE task_id = ?", (task_id,)).fetchone()
        return dict(row)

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
