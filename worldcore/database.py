"""Local-first SQLite task persistence with tenant isolation and durable leases.

This module uses only the Python standard library. SQLite is the Free Core
default; no hosted database, network service, or paid provider is required.
"""

from __future__ import annotations

from contextlib import contextmanager
import math
import sqlite3
import time
from pathlib import Path
from threading import RLock
from typing import Any, Iterator
from uuid import uuid4


class TaskStore:
    """SQLite task repository with atomic claims and crash-recoverable leases.

    A task claim returns a random lease token. Only the current, unexpired token
    may heartbeat or complete that claim. Expired claims can be reclaimed by a
    later worker. A missing tenant_id addresses only local Free Core rows whose
    tenant_id is SQL NULL.
    """

    def __init__(
        self,
        database_path: str | Path = "data/worldcore.db",
        *,
        busy_timeout_ms: int = 10_000,
    ) -> None:
        if isinstance(busy_timeout_ms, bool) or not isinstance(busy_timeout_ms, int):
            raise ValueError("busy_timeout_ms must be an integer")
        if not 1 <= busy_timeout_ms <= 120_000:
            raise ValueError("busy_timeout_ms must be between 1 and 120000")
        self.database_path = str(database_path)
        self.busy_timeout_ms = busy_timeout_ms
        self._lock = RLock()
        self._uri = False
        self._memory_keeper: sqlite3.Connection | None = None
        if self.database_path == ":memory:":
            self._database_target = f"file:worldcore-{uuid4().hex}?mode=memory&cache=shared"
            self._uri = True
            self._memory_keeper = sqlite3.connect(
                self._database_target, uri=True, timeout=busy_timeout_ms / 1000,
                check_same_thread=False,
            )
        else:
            self._database_target = self.database_path
            Path(self.database_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(
            self._database_target,
            timeout=self.busy_timeout_ms / 1000,
            uri=self._uri,
        )
        connection.row_factory = sqlite3.Row
        connection.execute(f"PRAGMA busy_timeout = {self.busy_timeout_ms}")
        connection.execute("PRAGMA foreign_keys = ON")
        if not self._uri:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.execute("PRAGMA synchronous = NORMAL")
        return connection

    @staticmethod
    def _scope(tenant_id: str | None) -> tuple[str, tuple[str, ...]]:
        if tenant_id is None:
            return "tenant_id IS NULL", ()
        if not isinstance(tenant_id, str) or not tenant_id.strip() or len(tenant_id) > 200:
            raise ValueError("tenant_id must be None or a non-empty string of at most 200 chars")
        return "tenant_id = ?", (tenant_id,)

    @staticmethod
    def _required_text(value: str, field: str, *, maximum: int = 20_000) -> str:
        if not isinstance(value, str) or not value.strip() or len(value) > maximum:
            raise ValueError(f"{field} must be a non-empty string of at most {maximum} chars")
        return value

    @contextmanager
    def _session(self) -> Iterator[sqlite3.Connection]:
        """Commit successful units of work and always close the connection."""
        connection = self._connect()
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _initialize(self) -> None:
        with self._lock, self._session() as connection:
            connection.execute(
                """CREATE TABLE IF NOT EXISTS tasks (
                    task_id TEXT PRIMARY KEY,
                    prompt TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    model TEXT NOT NULL,
                    status TEXT NOT NULL CHECK(status IN ('queued','running','succeeded','failed')),
                    result TEXT,
                    error TEXT,
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    tenant_id TEXT,
                    lease_token TEXT,
                    lease_expires_at REAL,
                    attempt_count INTEGER NOT NULL DEFAULT 0 CHECK(attempt_count >= 0),
                    priority INTEGER NOT NULL DEFAULT 0
                )"""
            )
            columns = {
                row["name"] for row in connection.execute("PRAGMA table_info(tasks)")
            }
            migrations = (
                ("result", "TEXT"),
                ("error", "TEXT"),
                ("updated_at", "TEXT"),
                ("tenant_id", "TEXT"),
                ("lease_token", "TEXT"),
                ("lease_expires_at", "REAL"),
                ("attempt_count", "INTEGER NOT NULL DEFAULT 0"),
                ("priority", "INTEGER NOT NULL DEFAULT 0"),
            )
            for name, declaration in migrations:
                if name not in columns:
                    connection.execute(f"ALTER TABLE tasks ADD COLUMN {name} {declaration}")
            connection.execute(
                """CREATE INDEX IF NOT EXISTS idx_tasks_claim
                   ON tasks(status, priority DESC, created_at, task_id)"""
            )
            connection.execute(
                """CREATE INDEX IF NOT EXISTS idx_tasks_tenant_status
                   ON tasks(tenant_id, status, priority DESC, created_at)"""
            )
            connection.execute(
                """CREATE INDEX IF NOT EXISTS idx_tasks_lease_expiry
                   ON tasks(status, lease_expires_at)"""
            )
            connection.execute(
                """CREATE TABLE IF NOT EXISTS task_events (
                    event_id TEXT PRIMARY KEY,
                    task_id TEXT NOT NULL REFERENCES tasks(task_id) ON DELETE CASCADE,
                    tenant_id TEXT,
                    event_type TEXT NOT NULL,
                    detail TEXT,
                    occurred_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
                )"""
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_task_events_scope "
                "ON task_events(tenant_id, task_id, occurred_at)"
            )

    def create_task(
        self, *, prompt: str, provider: str, model: str,
        tenant_id: str | None = None, priority: int = 0,
    ) -> dict[str, Any]:
        prompt = self._required_text(prompt, "prompt")
        provider = self._required_text(provider, "provider", maximum=100)
        model = self._required_text(model, "model", maximum=200)
        self._scope(tenant_id)
        if isinstance(priority, bool) or not isinstance(priority, int):
            raise ValueError("priority must be an integer")
        if not -1000 <= priority <= 1000:
            raise ValueError("priority must be between -1000 and 1000")
        task_id = str(uuid4())
        with self._lock, self._session() as connection:
            connection.execute(
                """INSERT INTO tasks
                   (task_id,prompt,provider,model,status,tenant_id,priority)
                   VALUES (?,?,?,?, 'queued',?,?)""",
                (task_id, prompt, provider, model, tenant_id, priority),
            )
            connection.execute(
                "INSERT INTO task_events(event_id,task_id,tenant_id,event_type) VALUES (?,?,?,'created')",
                (str(uuid4()), task_id, tenant_id),
            )
            row = connection.execute(
                "SELECT * FROM tasks WHERE task_id = ?", (task_id,)
            ).fetchone()
        return dict(row)

    def claim_task(
        self, task_id: str | None = None, *, tenant_id: str | None = None,
        lease_seconds: float = 120.0, max_attempts: int = 3,
    ) -> dict[str, Any] | None:
        if isinstance(lease_seconds, bool) or not isinstance(lease_seconds, (int, float)):
            raise ValueError("lease_seconds must be a finite positive number")
        if not math.isfinite(lease_seconds) or not 1 <= lease_seconds <= 86_400:
            raise ValueError("lease_seconds must be between 1 and 86400")
        if isinstance(max_attempts, bool) or not isinstance(max_attempts, int):
            raise ValueError("max_attempts must be an integer")
        if not 1 <= max_attempts <= 100:
            raise ValueError("max_attempts must be between 1 and 100")
        scope_sql, scope_params = self._scope(tenant_id)
        now = time.time()
        token = str(uuid4())
        with self._lock, self._session() as connection:
            connection.execute("BEGIN IMMEDIATE")
            # Expired claims consume an attempt. Exhausted tasks become terminal.
            connection.execute(
                f"""UPDATE tasks SET status='failed', error='LeaseExpiredMaxAttempts',
                    lease_token=NULL, lease_expires_at=NULL,
                    updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')
                    WHERE status='running' AND lease_expires_at <= ?
                    AND attempt_count >= ? AND {scope_sql}""",
                (now, max_attempts, *scope_params),
            )
            eligible = "(status='queued' OR (status='running' AND lease_expires_at <= ?))"
            params: tuple[Any, ...] = (now, *scope_params)
            if task_id is None:
                row = connection.execute(
                    f"""SELECT task_id FROM tasks WHERE {eligible} AND {scope_sql}
                        ORDER BY priority DESC, created_at, task_id LIMIT 1""",
                    params,
                ).fetchone()
            else:
                row = connection.execute(
                    f"""SELECT task_id FROM tasks WHERE task_id=? AND {eligible}
                        AND {scope_sql}""",
                    (task_id, *params),
                ).fetchone()
            if row is None:
                return None
            claimed = connection.execute(
                f"""UPDATE tasks SET status='running', lease_token=?, lease_expires_at=?,
                    attempt_count=attempt_count+1, error=NULL,
                    updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')
                    WHERE task_id=? AND {eligible} AND {scope_sql}""",
                (token, now + float(lease_seconds), row["task_id"], now, *scope_params),
            )
            if claimed.rowcount != 1:
                return None
            connection.execute(
                """INSERT INTO task_events(event_id,task_id,tenant_id,event_type)
                   VALUES (?,?,?,'claimed')""",
                (str(uuid4()), row["task_id"], tenant_id),
            )
            result = connection.execute(
                f"SELECT * FROM tasks WHERE task_id=? AND {scope_sql}",
                (row["task_id"], *scope_params),
            ).fetchone()
        return dict(result) if result else None

    def heartbeat_task(
        self, task_id: str, lease_token: str, *, tenant_id: str | None = None,
        lease_seconds: float = 120.0,
    ) -> bool:
        if isinstance(lease_seconds, bool) or not isinstance(lease_seconds, (int, float)):
            raise ValueError("lease_seconds must be a finite positive number")
        if not math.isfinite(lease_seconds) or not 1 <= lease_seconds <= 86_400:
            raise ValueError("lease_seconds must be between 1 and 86400")
        if not isinstance(lease_token, str) or not lease_token:
            raise ValueError("lease_token is required")
        scope_sql, scope_params = self._scope(tenant_id)
        now = time.time()
        with self._lock, self._session() as connection:
            cursor = connection.execute(
                f"""UPDATE tasks SET lease_expires_at=?,
                    updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')
                    WHERE task_id=? AND {scope_sql} AND status='running'
                    AND lease_token=? AND lease_expires_at > ?""",
                (now + float(lease_seconds), task_id, *scope_params, lease_token, now),
            )
        return cursor.rowcount == 1

    def set_task_state(
        self, task_id: str, status: str, *, result: str | None = None,
        error: str | None = None, tenant_id: str | None = None,
        lease_token: str | None = None,
    ) -> dict[str, Any] | None:
        if status not in {"succeeded", "failed"}:
            raise ValueError("Only succeeded or failed are valid completion states")
        if result is not None and not isinstance(result, str):
            raise ValueError("result must be text or None")
        if error is not None and not isinstance(error, str):
            raise ValueError("error must be text or None")
        scope_sql, scope_params = self._scope(tenant_id)
        now = time.time()
        with self._lock, self._session() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                f"SELECT status,lease_token,lease_expires_at FROM tasks "
                f"WHERE task_id=? AND {scope_sql}",
                (task_id, *scope_params),
            ).fetchone()
            if row is None:
                return None
            if row["status"] == "queued":
                raise ValueError("A queued task must be claimed before completion")
            if row["status"] != "running":
                return None
            if (
                not lease_token or row["lease_token"] != lease_token
                or row["lease_expires_at"] is None or row["lease_expires_at"] <= now
            ):
                return None
            cursor = connection.execute(
                f"""UPDATE tasks SET status=?, result=?, error=?, lease_token=NULL,
                    lease_expires_at=NULL,
                    updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')
                    WHERE task_id=? AND {scope_sql} AND status='running'
                    AND lease_token=? AND lease_expires_at > ?""",
                (status, result, error, task_id, *scope_params, lease_token, now),
            )
            if cursor.rowcount != 1:
                return None
            connection.execute(
                """INSERT INTO task_events(event_id,task_id,tenant_id,event_type,detail)
                   VALUES (?,?,?,?,?)""",
                (str(uuid4()), task_id, tenant_id, status, error),
            )
            updated = connection.execute(
                f"SELECT * FROM tasks WHERE task_id=? AND {scope_sql}",
                (task_id, *scope_params),
            ).fetchone()
        return dict(updated) if updated else None

    def list_tasks(
        self, limit: int = 50, *, tenant_id: str | None = None,
    ) -> list[dict[str, Any]]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise ValueError("limit must be an integer between 1 and 500")
        scope_sql, scope_params = self._scope(tenant_id)
        with self._lock, self._session() as connection:
            rows = connection.execute(
                f"""SELECT * FROM tasks WHERE {scope_sql}
                    ORDER BY created_at DESC, task_id DESC LIMIT ?""",
                (*scope_params, limit),
            ).fetchall()
        return [dict(row) for row in rows]

    def get_task(
        self, task_id: str, *, tenant_id: str | None = None,
    ) -> dict[str, Any] | None:
        scope_sql, scope_params = self._scope(tenant_id)
        with self._lock, self._session() as connection:
            row = connection.execute(
                f"SELECT * FROM tasks WHERE task_id=? AND {scope_sql}",
                (task_id, *scope_params),
            ).fetchone()
        return dict(row) if row else None

    def task_events(
        self, task_id: str, *, tenant_id: str | None = None, limit: int = 100,
    ) -> list[dict[str, Any]]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise ValueError("limit must be an integer between 1 and 500")
        scope_sql, scope_params = self._scope(tenant_id)
        with self._lock, self._session() as connection:
            visible = connection.execute(
                f"SELECT 1 FROM tasks WHERE task_id=? AND {scope_sql}",
                (task_id, *scope_params),
            ).fetchone()
            if visible is None:
                return []
            rows = connection.execute(
                f"""SELECT * FROM task_events WHERE task_id=? AND {scope_sql}
                    ORDER BY occurred_at, event_id LIMIT ?""",
                (task_id, *scope_params, limit),
            ).fetchall()
        return [dict(row) for row in rows]
