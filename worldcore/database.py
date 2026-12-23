"""Local SQLite persistence for WORLDCORE tasks (standard library only)."""

from __future__ import annotations

import math
import sqlite3
from pathlib import Path
from threading import RLock
from typing import Any
from uuid import uuid4

from worldcore.schema_migrations import run_migrations


def _is_finite_number(value: int | float) -> bool:
    try:
        return math.isfinite(float(value))
    except (OverflowError, ValueError):
        return False


class TaskQueueFull(RuntimeError):
    """Raised when an account or organization reaches its pending-task quota."""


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
                    status TEXT NOT NULL CHECK(
                        status IN ('queued', 'running', 'succeeded', 'failed')
                    ),
                    result TEXT,
                    error TEXT,
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
                    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
                    owner_id TEXT
                )
            """)
        run_migrations(self.database_path)

    def create_task(
        self, *, prompt: str, provider: str, model: str,
        tenant_id: str | None = None, owner_id: str | None = None,
        priority: int = 0,
        max_pending_per_scope: int = 100,
    ) -> dict[str, Any]:
        if (
            isinstance(priority, bool)
            or not isinstance(priority, int)
            or not -1000 <= priority <= 1000
        ):
            raise ValueError("priority must be an integer between -1000 and 1000")
        if (
            isinstance(max_pending_per_scope, bool)
            or not isinstance(max_pending_per_scope, int)
            or not 1 <= max_pending_per_scope <= 10_000
        ):
            raise ValueError(
                "max_pending_per_scope must be an integer between 1 and 10000"
            )
        task_id = str(uuid4())
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            if tenant_id is not None:
                scope_sql = "tenant_id = ?"
                scope_values: tuple[object, ...] = (tenant_id,)
            elif owner_id is not None:
                scope_sql = "owner_id = ? AND tenant_id IS NULL"
                scope_values = (owner_id,)
            else:
                scope_sql = "owner_id IS NULL AND tenant_id IS NULL"
                scope_values = ()
            pending = connection.execute(
                "SELECT COUNT(*) FROM tasks WHERE " + scope_sql +
                " AND status IN ('queued','running')",
                scope_values,
            ).fetchone()[0]
            if pending >= max_pending_per_scope:
                raise TaskQueueFull("Pending task quota reached for this scope")
            connection.execute(
                "INSERT INTO tasks(task_id, prompt, provider, model, status, "
                "tenant_id, owner_id, priority) "
                "VALUES (?, ?, ?, ?, 'queued', ?, ?, ?)",
                (task_id, prompt, provider, model, tenant_id, owner_id, priority),
            )
            row = connection.execute("SELECT * FROM tasks WHERE task_id = ?", (task_id,)).fetchone()
        return dict(row)

    def claim_task(
        self,
        task_id: str | None = None,
        *,
        owner_id: str | None = None,
        tenant_id: str | None = None,
        lease_seconds: float = 120.0,
        max_attempts: int = 3,
        max_running_per_scope: int = 2,
    ) -> dict[str, Any] | None:
        """Claim work with durable round-robin fairness and per-scope concurrency."""
        if (
            isinstance(lease_seconds, bool)
            or not isinstance(lease_seconds, (int, float))
            or not _is_finite_number(lease_seconds)
            or lease_seconds <= 0
            or lease_seconds > 2_592_000
        ):
            raise ValueError("lease_seconds must be finite and between 0 and 30 days")
        if (
            isinstance(max_attempts, bool)
            or not isinstance(max_attempts, int)
            or not 1 <= max_attempts <= 100
        ):
            raise ValueError("max_attempts must be an integer between 1 and 100")
        if (
            isinstance(max_running_per_scope, bool)
            or not isinstance(max_running_per_scope, int)
            or not 1 <= max_running_per_scope <= 64
        ):
            raise ValueError(
                "max_running_per_scope must be an integer between 1 and 64"
            )

        lease_duration = max(1, math.ceil(lease_seconds))
        lease_token = str(uuid4())
        scope_expr = (
            "CASE WHEN tenant_id IS NOT NULL THEN 'tenant:' || tenant_id "
            "WHEN owner_id IS NOT NULL THEN 'owner:' || owner_id ELSE 'global' END"
        )
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            now = "CAST(strftime('%s','now') AS INTEGER)"
            connection.execute(
                "UPDATE tasks SET status='failed',error='TaskCancelled',"
                "lease_token=NULL,lease_expires_at=NULL,heartbeat_at=NULL,"
                "cancel_requested_at=NULL,next_attempt_at=NULL,"
                "updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') "
                "WHERE status='running' AND cancel_requested_at IS NOT NULL "
                "AND (lease_expires_at IS NULL OR lease_expires_at <= " + now + ")"
            )
            connection.execute(
                "UPDATE tasks SET status='failed', error='LeaseExpiredMaxAttempts', "
                "lease_token=NULL, lease_expires_at=NULL, "
                "heartbeat_at=NULL,next_attempt_at=NULL,cancel_requested_at=NULL,"
                "updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') "
                "WHERE status='running' AND "
                "(lease_expires_at IS NULL OR lease_expires_at <= " + now + ") "
                "AND COALESCE(attempt_count,0) >= ?",
                (max_attempts,),
            )
            connection.execute(
                "INSERT OR IGNORE INTO task_dead_letters"
                "(task_id,scope_key,attempt_count,error_code,failed_at) "
                "SELECT task_id, " + scope_expr + ", COALESCE(attempt_count,0), "
                "'LeaseExpiredMaxAttempts', " + now + " FROM tasks "
                "WHERE status='failed' AND error='LeaseExpiredMaxAttempts'"
            )

            clauses = [
                "((status = 'queued' AND (next_attempt_at IS NULL OR "
                "next_attempt_at <= " + now + ")) OR "
                "(status = 'running' AND (lease_expires_at IS NULL OR "
                "lease_expires_at <= " + now + ")))",
                "COALESCE(attempt_count,0) < ?",
            ]
            parameters: list[object] = [max_attempts]
            if owner_id is not None:
                clauses.append("owner_id = ?")
                parameters.append(owner_id)
            if tenant_id is not None:
                clauses.append("tenant_id = ?")
                parameters.append(tenant_id)

            selected_id: str | None = None
            selected_scope: str | None = None
            if task_id is not None:
                clauses.append("task_id = ?")
                parameters.append(task_id)
                row = connection.execute(
                    "SELECT task_id, " + scope_expr + " AS scope_key "
                    "FROM tasks WHERE " + " AND ".join(clauses) + " LIMIT 1",
                    parameters,
                ).fetchone()
                if row is None:
                    return None
                selected_id = str(row["task_id"])
                selected_scope = str(row["scope_key"])
                active = connection.execute(
                    "SELECT COUNT(*) FROM tasks WHERE " + scope_expr +
                    " = ? AND status='running' AND lease_expires_at > " + now,
                    (selected_scope,),
                ).fetchone()[0]
                if selected_scope != "global" and active >= max_running_per_scope:
                    return None
            else:
                candidate_clauses = [
                    "((candidate.status = 'queued' AND "
                    "(candidate.next_attempt_at IS NULL OR "
                    "candidate.next_attempt_at <= " + now + ")) OR "
                    "(candidate.status = 'running' AND "
                    "(candidate.lease_expires_at IS NULL OR "
                    "candidate.lease_expires_at <= " + now + ")))",
                    "COALESCE(candidate.attempt_count,0) < ?",
                ]
                candidate_parameters: list[object] = [max_attempts]
                if owner_id is not None:
                    candidate_clauses.append("candidate.owner_id = ?")
                    candidate_parameters.append(owner_id)
                if tenant_id is not None:
                    candidate_clauses.append("candidate.tenant_id = ?")
                    candidate_parameters.append(tenant_id)
                eligible = " AND ".join(candidate_clauses)
                active_scope = (
                    "CASE WHEN active.tenant_id IS NOT NULL THEN 'tenant:' || active.tenant_id "
                    "WHEN active.owner_id IS NOT NULL THEN 'owner:' || active.owner_id "
                    "ELSE 'global' END"
                )
                candidate_scope = (
                    "CASE WHEN candidate.tenant_id IS NOT NULL "
                    "THEN 'tenant:' || candidate.tenant_id "
                    "WHEN candidate.owner_id IS NOT NULL "
                    "THEN 'owner:' || candidate.owner_id ELSE 'global' END"
                )
                scope_query = (
                    "SELECT DISTINCT " + candidate_scope + " AS scope_key "
                    "FROM tasks AS candidate WHERE " + eligible +
                    " AND (" + candidate_scope + " = 'global' OR "
                    "(SELECT COUNT(*) FROM tasks AS active WHERE " +
                    active_scope + " = " + candidate_scope +
                    " AND active.status='running' AND active.lease_expires_at > " +
                    now + ") < ?)"
                )
                scope_rows = connection.execute(
                    scope_query, [*candidate_parameters, max_running_per_scope]
                ).fetchall()
                if not scope_rows:
                    return None
                cursor = connection.execute(
                    "SELECT last_scope_key FROM task_scheduler_state "
                    "WHERE singleton_id=1"
                ).fetchone()
                last_scope = cursor["last_scope_key"] if cursor else None
                ordered_scopes = sorted(str(row["scope_key"]) for row in scope_rows)
                selected_scope = next(
                    (scope for scope in ordered_scopes
                     if last_scope is None or scope > last_scope),
                    ordered_scopes[0],
                )
                scope_clauses = list(clauses)
                scope_parameters = list(parameters)
                scope_clauses.append(scope_expr + " = ?")
                scope_parameters.append(selected_scope)
                row = connection.execute(
                    "SELECT task_id FROM tasks WHERE " +
                    " AND ".join(scope_clauses) +
                    " ORDER BY priority DESC, created_at, task_id LIMIT 1",
                    scope_parameters,
                ).fetchone()
                if row is None:
                    return None
                selected_id = str(row["task_id"])

            claimed = connection.execute(
                """UPDATE tasks SET status = 'running',
                   lease_token = ?,
                   lease_expires_at = CAST(strftime('%s','now') AS INTEGER) + ?,
                   heartbeat_at = CAST(strftime('%s','now') AS INTEGER),
                   next_attempt_at = NULL,
                   cancel_requested_at = NULL,
                   attempt_count = COALESCE(attempt_count, 0) + 1,
                   updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
                   WHERE task_id = ? AND (
                       status = 'queued' OR
                       (status = 'running' AND (lease_expires_at IS NULL
                        OR lease_expires_at <= CAST(strftime('%s','now') AS INTEGER)))
                   )""",
                (lease_token, lease_duration, selected_id),
            )
            if claimed.rowcount != 1:
                return None
            if task_id is None and selected_scope is not None:
                connection.execute(
                    "INSERT INTO task_scheduler_state(singleton_id,last_scope_key) "
                    "VALUES(1,?) ON CONFLICT(singleton_id) DO UPDATE SET "
                    "last_scope_key=excluded.last_scope_key",
                    (selected_scope,),
                )
            task = connection.execute(
                "SELECT * FROM tasks WHERE task_id = ?", (selected_id,)
            ).fetchone()
        return dict(task)

    def heartbeat_task(
        self, task_id: str, lease_token: str, *, lease_seconds: float = 120.0
    ) -> dict[str, Any] | None:
        """Extend only the current, still-live lease and record its heartbeat."""
        if (
            isinstance(lease_seconds, bool)
            or not isinstance(lease_seconds, (int, float))
            or not _is_finite_number(lease_seconds)
            or lease_seconds <= 0
            or lease_seconds > 2_592_000
        ):
            raise ValueError("lease_seconds must be finite and positive, up to 30 days")
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            now = "CAST(strftime('%s','now') AS INTEGER)"
            cursor = connection.execute(
                "UPDATE tasks SET lease_expires_at=" + now + " + ?, "
                "heartbeat_at=" + now + ", "
                "updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') "
                "WHERE task_id=? AND status='running' AND lease_token=? "
                "AND lease_expires_at > " + now,
                (math.ceil(lease_seconds), task_id, lease_token),
            )
            if cursor.rowcount != 1:
                return None
            row = connection.execute(
                "SELECT * FROM tasks WHERE task_id=?", (task_id,)
            ).fetchone()
        return dict(row)

    def is_cancel_requested(self, task_id: str, lease_token: str) -> bool:
        with self._lock, self._connect() as connection:
            row = connection.execute(
                "SELECT 1 FROM tasks WHERE task_id=? AND status='running' "
                "AND lease_token=? AND cancel_requested_at IS NOT NULL",
                (task_id, lease_token),
            ).fetchone()
        return row is not None

    def request_task_cancel(
        self, task_id: str, *, owner_id: str | None = None,
        tenant_id: str | None = None,
    ) -> dict[str, Any] | None:
        """Cancel queued work immediately or request cooperative running cancellation."""
        if (owner_id is None) == (tenant_id is None):
            raise ValueError("exactly one owner_id or tenant_id scope is required")
        if not (owner_id or tenant_id):
            raise ValueError("task cancellation scope must not be empty")
        clauses = ["task_id=?"]
        values: list[object] = [task_id]
        if tenant_id is not None:
            clauses.append("tenant_id=?")
            values.append(tenant_id)
        elif owner_id is not None:
            clauses.append("owner_id=? AND tenant_id IS NULL")
            values.append(owner_id)
        where = " AND ".join(clauses)
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT * FROM tasks WHERE " + where, values
            ).fetchone()
            if row is None:
                return None
            if row["status"] == "queued":
                connection.execute(
                    "UPDATE tasks SET status='failed',error='TaskCancelled',"
                    "next_attempt_at=NULL,updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') "
                    "WHERE task_id=? AND status='queued'",
                    (task_id,),
                )
            elif row["status"] == "running":
                now_value = connection.execute(
                    "SELECT CAST(strftime('%s','now') AS INTEGER)"
                ).fetchone()[0]
                if row["lease_expires_at"] is None or row["lease_expires_at"] <= now_value:
                    connection.execute(
                        "UPDATE tasks SET status='failed',error='TaskCancelled',"
                        "lease_token=NULL,lease_expires_at=NULL,heartbeat_at=NULL,"
                        "cancel_requested_at=NULL,next_attempt_at=NULL,"
                        "updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') "
                        "WHERE task_id=? AND status='running'",
                        (task_id,),
                    )
                else:
                    connection.execute(
                        "UPDATE tasks SET cancel_requested_at="
                        "CAST(strftime('%s','now') AS INTEGER),"
                        "updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') "
                        "WHERE task_id=? AND status='running'",
                        (task_id,),
                    )
            result = connection.execute(
                "SELECT * FROM tasks WHERE task_id=?", (task_id,)
            ).fetchone()
        return dict(result)

    def retry_task(
        self, task_id: str, *, lease_token: str, error_code: str,
        delay_seconds: float, max_attempts: int = 3,
    ) -> dict[str, Any] | None:
        """Return a retryable failure to the durable queue or dead-letter it."""
        if (
            isinstance(delay_seconds, bool)
            or not isinstance(delay_seconds, (int, float))
            or not _is_finite_number(delay_seconds)
            or delay_seconds < 0
            or delay_seconds > 86_400
        ):
            raise ValueError("delay_seconds must be finite and between 0 and 86400")
        if (
            isinstance(max_attempts, bool)
            or not isinstance(max_attempts, int)
            or not 1 <= max_attempts <= 100
        ):
            raise ValueError("max_attempts must be an integer between 1 and 100")
        if not isinstance(error_code, str) or not error_code.isidentifier():
            raise ValueError("error_code must be a sanitized exception identifier")
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            now = "CAST(strftime('%s','now') AS INTEGER)"
            current = connection.execute(
                "SELECT * FROM tasks WHERE task_id=? AND status='running' "
                "AND lease_token=? AND lease_expires_at > " + now,
                (task_id, lease_token),
            ).fetchone()
            if current is None:
                return None
            if current["cancel_requested_at"] is not None:
                status, error = "failed", "TaskCancelled"
                connection.execute(
                    "UPDATE tasks SET status=?,error=?,lease_token=NULL,"
                    "lease_expires_at=NULL,heartbeat_at=NULL,next_attempt_at=NULL,"
                    "updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE task_id=?",
                    (status, error, task_id),
                )
            elif int(current["attempt_count"]) >= max_attempts:
                status, error = "failed", error_code
                connection.execute(
                    "UPDATE tasks SET status=?,error=?,lease_token=NULL,"
                    "lease_expires_at=NULL,heartbeat_at=NULL,next_attempt_at=NULL,"
                    "updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE task_id=?",
                    (status, error, task_id),
                )
                scope = (
                    "tenant:" + str(current["tenant_id"])
                    if current["tenant_id"] is not None
                    else "owner:" + str(current["owner_id"])
                    if current["owner_id"] is not None
                    else "global"
                )
                connection.execute(
                    "INSERT OR IGNORE INTO task_dead_letters"
                    "(task_id,scope_key,attempt_count,error_code,failed_at) "
                    "VALUES(?,?,?,?, " + now + ")",
                    (task_id, scope, current["attempt_count"], error_code),
                )
            else:
                status, error = "queued", error_code
                connection.execute(
                    "UPDATE tasks SET status=?,error=?,lease_token=NULL,"
                    "lease_expires_at=NULL,heartbeat_at=NULL,"
                    "next_attempt_at=" + now + " + ?,"
                    "updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') "
                    "WHERE task_id=?",
                    (status, error, math.ceil(delay_seconds), task_id),
                )
            row = connection.execute(
                "SELECT * FROM tasks WHERE task_id=?", (task_id,)
            ).fetchone()
        return dict(row)

    def list_dead_letters(
        self, limit: int = 50, *, owner_id: str | None = None,
        tenant_id: str | None = None,
    ) -> list[dict[str, Any]]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 200:
            raise ValueError("limit must be an integer between 1 and 200")
        if (owner_id is None) == (tenant_id is None):
            raise ValueError("exactly one owner_id or tenant_id scope is required")
        if not (owner_id or tenant_id):
            raise ValueError("dead-letter scope must not be empty")
        clauses: list[str] = []
        values: list[object] = []
        if tenant_id is not None:
            clauses.append("t.tenant_id=?")
            values.append(tenant_id)
        elif owner_id is not None:
            clauses.append("t.owner_id=? AND t.tenant_id IS NULL")
            values.append(owner_id)
        query = (
            "SELECT d.task_id,d.scope_key,d.attempt_count,d.error_code,d.failed_at "
            "FROM task_dead_letters d JOIN tasks t ON t.task_id=d.task_id"
        )
        if clauses:
            query += " WHERE " + " AND ".join(clauses)
        query += " ORDER BY d.failed_at DESC,d.task_id LIMIT ?"
        values.append(limit)
        with self._lock, self._connect() as connection:
            rows = connection.execute(query, values).fetchall()
        return [dict(row) for row in rows]

    def set_task_state(
        self,
        task_id: str,
        status: str,
        *,
        result: str | None = None,
        error: str | None = None,
        lease_token: str | None = None,
    ) -> dict[str, Any] | None:
        """Finish a task only when the caller still owns its active lease."""
        transitions = {"succeeded": "running", "failed": "running"}
        if status not in transitions:
            raise ValueError("Only succeeded or failed are valid completion states")
        expected = transitions[status]
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            current = connection.execute(
                "SELECT status, lease_token, lease_expires_at FROM tasks WHERE task_id = ?",
                (task_id,)
            ).fetchone()
            if current is None:
                return None
            if current["status"] == "queued":
                raise ValueError("A queued task must be claimed before completion")
            if current["status"] != expected or current["lease_token"] != lease_token:
                return None
            if (
                current["lease_expires_at"] is not None
                and current["lease_expires_at"] <= int(
                    connection.execute("SELECT CAST(strftime('%s','now') AS INTEGER)")
                    .fetchone()[0]
                )
            ):
                return None
            cursor = connection.execute(
                """UPDATE tasks SET status = ?, result = ?, error = ?,
                   lease_token = NULL, lease_expires_at = NULL,
                   heartbeat_at = NULL, next_attempt_at = NULL,
                   cancel_requested_at = NULL,
                   updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
                   WHERE task_id = ? AND status = ? AND lease_token IS ?
                   AND (lease_expires_at IS NULL OR lease_expires_at >
                        CAST(strftime('%s','now') AS INTEGER))""",
                (status, result, error, task_id, expected, lease_token),
            )
            if cursor.rowcount != 1:
                return None
            if status == "failed" and error != "TaskCancelled":
                current_scope = connection.execute(
                    "SELECT tenant_id,owner_id,attempt_count FROM tasks WHERE task_id=?",
                    (task_id,),
                ).fetchone()
                scope_key = (
                    "tenant:" + str(current_scope["tenant_id"])
                    if current_scope["tenant_id"] is not None
                    else "owner:" + str(current_scope["owner_id"])
                    if current_scope["owner_id"] is not None
                    else "global"
                )
                connection.execute(
                    "INSERT OR IGNORE INTO task_dead_letters"
                    "(task_id,scope_key,attempt_count,error_code,failed_at) "
                    "VALUES(?,?,?,?,CAST(strftime('%s','now') AS INTEGER))",
                    (task_id, scope_key, current_scope["attempt_count"], error or "TaskFailed"),
                )
            row = connection.execute(
                "SELECT * FROM tasks WHERE task_id = ?", (task_id,)
            ).fetchone()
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
