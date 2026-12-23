"""Durable SQLite queue for OMEGA specialist-agent tasks.

This store contains agent task data, not kernel authority, credentials, legal records,
or payment state. Claims are fenced with random tokens and recoverable leases.
"""
from __future__ import annotations

import json
import math
import sqlite3
from pathlib import Path
from threading import RLock
from typing import Any
from uuid import uuid4


_MAX_QUEUED_TASKS = 10_000
_MAX_QUEUED_TASKS_PER_TENANT = 1_000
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
            self._connection.execute(
                """CREATE TABLE IF NOT EXISTS omega_agent_tasks (
                    task_id TEXT PRIMARY KEY,
                    agent_id TEXT NOT NULL,
                    tenant_id TEXT NOT NULL DEFAULT 'default',
                    owner_id TEXT NOT NULL DEFAULT 'system',
                    objective TEXT NOT NULL,
                    state TEXT NOT NULL CHECK(state IN ('queued', 'running', 'succeeded', 'failed', 'cancelled')),
                    result TEXT,
                    error TEXT,
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
                    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
                    claimed_at TEXT,
                    claim_token TEXT,
                    attempt_count INTEGER NOT NULL DEFAULT 0,
                    max_attempts INTEGER NOT NULL DEFAULT 3,
                    next_run_at TEXT
                )"""
            )
            schema_row = self._connection.execute(
                "SELECT sql FROM sqlite_master WHERE type='table' AND name='omega_agent_tasks'"
            ).fetchone()
            schema_sql = str(schema_row["sql"] or "") if schema_row else ""
            if "'cancelled'" not in schema_sql:
                self._connection.execute("ALTER TABLE omega_agent_tasks RENAME TO omega_agent_tasks_legacy")
                self._connection.execute(
                    """CREATE TABLE omega_agent_tasks (
                        task_id TEXT PRIMARY KEY, agent_id TEXT NOT NULL,
                        tenant_id TEXT NOT NULL DEFAULT 'default',
                        owner_id TEXT NOT NULL DEFAULT 'system',
                        objective TEXT NOT NULL,
                        state TEXT NOT NULL CHECK(state IN ('queued','running','succeeded','failed','cancelled')),
                        result TEXT, error TEXT,
                        created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                        updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                        claimed_at TEXT, claim_token TEXT,
                        attempt_count INTEGER NOT NULL DEFAULT 0,
                        max_attempts INTEGER NOT NULL DEFAULT 3,
                        next_run_at TEXT
                    )"""
                )
                legacy_columns = {
                    str(row["name"]) for row in self._connection.execute(
                        "PRAGMA table_info(omega_agent_tasks_legacy)"
                    ).fetchall()
                }
                legacy_defaults = {
                    "tenant_id": "'default'",
                    "owner_id": "'system'",
                    "result": "NULL",
                    "error": "NULL",
                    "created_at": "strftime('%Y-%m-%dT%H:%M:%fZ','now')",
                    "updated_at": "strftime('%Y-%m-%dT%H:%M:%fZ','now')",
                    "claimed_at": "NULL",
                    "claim_token": "NULL",
                    "attempt_count": "0",
                    "max_attempts": "3",
                    "next_run_at": "NULL",
                }
                legacy_projection = {
                    name: name if name in legacy_columns else legacy_defaults[name]
                    for name in legacy_defaults
                }
                # Preserve all lifecycle/retry metadata when upgrading a database
                # created by an intermediate runtime schema.
                columns_to_copy = (
                    "task_id", "agent_id", "tenant_id", "owner_id", "objective",
                    "state", "result", "error", "created_at", "updated_at",
                    "claimed_at", "claim_token", "attempt_count", "max_attempts",
                    "next_run_at",
                )
                select_columns = [
                    name if name in {"task_id", "agent_id", "objective", "state"}
                    else legacy_projection[name]
                    for name in columns_to_copy
                ]
                self._connection.execute(
                    f"""INSERT INTO omega_agent_tasks({",".join(columns_to_copy)})
                        SELECT {",".join(select_columns)}
                        FROM omega_agent_tasks_legacy"""
                )
                self._connection.execute("DROP TABLE omega_agent_tasks_legacy")
            columns = {
                str(row["name"])
                for row in self._connection.execute(
                    "PRAGMA table_info(omega_agent_tasks)"
                ).fetchall()
            }
            if "tenant_id" not in columns:
                self._connection.execute(
                    "ALTER TABLE omega_agent_tasks ADD COLUMN tenant_id TEXT NOT NULL DEFAULT 'default'"
                )
            if "owner_id" not in columns:
                self._connection.execute(
                    "ALTER TABLE omega_agent_tasks ADD COLUMN owner_id TEXT NOT NULL DEFAULT 'system'"
                )
            if "attempt_count" not in columns:
                self._connection.execute(
                    "ALTER TABLE omega_agent_tasks ADD COLUMN attempt_count INTEGER NOT NULL DEFAULT 0"
                )
            if "max_attempts" not in columns:
                self._connection.execute(
                    "ALTER TABLE omega_agent_tasks ADD COLUMN max_attempts INTEGER NOT NULL DEFAULT 3"
                )
            if "next_run_at" not in columns:
                self._connection.execute(
                    "ALTER TABLE omega_agent_tasks ADD COLUMN next_run_at TEXT"
                )
            self._connection.execute(
                """CREATE INDEX IF NOT EXISTS idx_omega_agent_tasks_owner
                   ON omega_agent_tasks(tenant_id, owner_id, created_at, task_id)"""
            )
            self._connection.execute(
                """CREATE INDEX IF NOT EXISTS idx_omega_agent_tasks_queue
                   ON omega_agent_tasks(state, created_at, task_id)"""
            )
            self._connection.execute(
                """CREATE INDEX IF NOT EXISTS idx_omega_agent_tasks_due
                   ON omega_agent_tasks(state, next_run_at, created_at, task_id)"""
            )
            self._connection.execute(
                """CREATE INDEX IF NOT EXISTS idx_omega_agent_tasks_tenant_state
                   ON omega_agent_tasks(tenant_id, state)"""
            )
            self._connection.execute(
                """CREATE TABLE IF NOT EXISTS omega_agent_task_events (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    task_id TEXT NOT NULL,
                    tenant_id TEXT NOT NULL,
                    owner_id TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    details TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
                )"""
            )
            self._connection.execute(
                """CREATE INDEX IF NOT EXISTS idx_omega_agent_task_events_owner
                   ON omega_agent_task_events(task_id, tenant_id, owner_id, event_id)"""
            )

    @staticmethod
    def _decode(row: sqlite3.Row) -> dict[str, Any]:
        item = dict(row)
        item["result"] = json.loads(item["result"]) if item["result"] is not None else None
        item.pop("claim_token", None)
        return item

    def _record_event(
        self, task_id: str, tenant_id: str, owner_id: str,
        event_type: str, details: dict[str, Any] | None = None,
    ) -> None:
        """Append a minimal owner-scoped lifecycle audit event in the current transaction."""
        encoded = json.dumps(details or {}, sort_keys=True, separators=(",", ":"), allow_nan=False)
        self._connection.execute(
            """INSERT INTO omega_agent_task_events(
                   task_id, tenant_id, owner_id, event_type, details
               ) VALUES (?, ?, ?, ?, ?)""",
            (task_id, tenant_id, owner_id, event_type, encoded),
        )

    def list_task_events(
        self, task_id: str, *, tenant_id: str, owner_id: str, limit: int = 100
    ) -> list[dict[str, Any]]:
        if not task_id or not tenant_id or not owner_id:
            raise ValueError("task_id, tenant_id and owner_id are required")
        if (
            not isinstance(limit, int)
            or isinstance(limit, bool)
            or not 1 <= limit <= 500
        ):
            raise ValueError("limit must be between 1 and 500")
        with self._lock:
            rows = self._connection.execute(
                """SELECT event_id, task_id, event_type, details, created_at
                   FROM omega_agent_task_events
                   WHERE task_id=? AND tenant_id=? AND owner_id=?
                   ORDER BY event_id DESC LIMIT ?""",
                (task_id, tenant_id, owner_id, limit),
            ).fetchall()
        return [
            {**dict(row), "details": json.loads(row["details"])}
            for row in rows
        ]

    def create_task(
        self, task_id: str, agent_id: str, objective: str, *,
        tenant_id: str = "default", owner_id: str = "system",
        max_attempts: int = 3,
    ) -> dict[str, Any]:
        if (
            not isinstance(task_id, str)
            or not task_id.strip()
            or len(task_id.strip()) > 128
        ):
            raise ValueError("task_id must be a non-empty string of at most 128 characters")
        task_id = task_id.strip()
        if (
            not isinstance(agent_id, str)
            or not agent_id.strip()
            or len(agent_id.strip()) > 128
        ):
            raise ValueError("agent_id must be a non-empty string of at most 128 characters")
        agent_id = agent_id.strip()
        if not isinstance(tenant_id, str) or not tenant_id.strip() or len(tenant_id) > 128:
            raise ValueError("tenant_id must be a non-empty string of at most 128 characters")
        if not isinstance(owner_id, str) or not owner_id.strip() or len(owner_id) > 128:
            raise ValueError("owner_id must be a non-empty string of at most 128 characters")
        if (
            not isinstance(max_attempts, int)
            or isinstance(max_attempts, bool)
            or not 1 <= max_attempts <= 10
        ):
            raise ValueError("max_attempts must be between 1 and 10")
        if not isinstance(objective, str) or not objective.strip() or len(objective) > 20_000:
            raise ValueError("objective must contain 1 to 20000 characters")
        with self._lock, self._connection:
            self._connection.execute("BEGIN IMMEDIATE")
            queued = self._connection.execute(
                "SELECT COUNT(*) FROM omega_agent_tasks WHERE state='queued'"
            ).fetchone()[0]
            if int(queued) >= _MAX_QUEUED_TASKS:
                raise ValueError("agent task queue is full")
            tenant_queued = self._connection.execute(
                """SELECT COUNT(*) FROM omega_agent_tasks
                   WHERE tenant_id=? AND state='queued'""",
                (tenant_id.strip(),),
            ).fetchone()[0]
            if int(tenant_queued) >= _MAX_QUEUED_TASKS_PER_TENANT:
                raise ValueError("tenant agent task queue is full")
            try:
                self._connection.execute(
                    """INSERT INTO omega_agent_tasks(
                           task_id, agent_id, tenant_id, owner_id, objective, state,
                           max_attempts
                       ) VALUES (?, ?, ?, ?, ?, 'queued', ?)""",
                    (
                        task_id, agent_id, tenant_id.strip(), owner_id.strip(),
                        objective.strip(), max_attempts,
                    ),
                )
            except sqlite3.IntegrityError as exc:
                raise ValueError("task_id already exists") from exc
            row = self._connection.execute(
                "SELECT * FROM omega_agent_tasks WHERE task_id=?", (task_id,)
            ).fetchone()
            self._record_event(task_id, tenant_id.strip(), owner_id.strip(), "created",
                               {"agent_id": agent_id, "max_attempts": max_attempts})
        return self._decode(row)

    def claim_next(
        self, *, max_running: int = 4, max_running_per_tenant: int = 2
    ) -> dict[str, Any] | None:
        """Atomically claim due work under global and per-tenant concurrency caps.

        Tenants with fewer active tasks are preferred first. The immediate
        transaction makes the caps effective across multiple fleet processes
        sharing this SQLite database.
        """
        if (
            not isinstance(max_running, int)
            or isinstance(max_running, bool)
            or max_running < 1
        ):
            raise ValueError("max_running must be a positive integer")
        if (
            not isinstance(max_running_per_tenant, int)
            or isinstance(max_running_per_tenant, bool)
            or max_running_per_tenant < 1
        ):
            raise ValueError("max_running_per_tenant must be a positive integer")
        with self._lock, self._connection:
            self._connection.execute("BEGIN IMMEDIATE")
            active = self._connection.execute(
                "SELECT COUNT(*) FROM omega_agent_tasks WHERE state='running'"
            ).fetchone()[0]
            if int(active) >= max_running:
                return None
            row = self._connection.execute(
                """SELECT task.task_id
                   FROM omega_agent_tasks AS task
                   WHERE task.state='queued'
                     AND (task.next_run_at IS NULL OR task.next_run_at <=
                          strftime('%Y-%m-%dT%H:%M:%fZ','now'))
                     AND (
                         SELECT COUNT(*) FROM omega_agent_tasks AS active
                         WHERE active.tenant_id=task.tenant_id
                           AND active.state='running'
                     ) < ?
                   ORDER BY (
                       SELECT COUNT(*) FROM omega_agent_tasks AS active
                       WHERE active.tenant_id=task.tenant_id
                         AND active.state='running'
                   ) ASC, task.created_at ASC, task.task_id ASC
                   LIMIT 1""",
                (max_running_per_tenant,),
            ).fetchone()
            if row is None:
                return None
            token = str(uuid4())
            cursor = self._connection.execute(
                """UPDATE omega_agent_tasks SET state='running', attempt_count=attempt_count+1,
                   claimed_at=strftime('%Y-%m-%dT%H:%M:%fZ', 'now'),
                   claim_token=?, updated_at=strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
                   WHERE task_id=? AND state='queued'""",
                (token, row["task_id"]),
            )
            if cursor.rowcount != 1:
                return None
            claimed = self._connection.execute(
                "SELECT * FROM omega_agent_tasks WHERE task_id=?", (row["task_id"],)
            ).fetchone()
            result = dict(claimed)
            self._record_event(
                str(result["task_id"]), str(result["tenant_id"]), str(result["owner_id"]),
                "claimed", {"attempt_count": int(result["attempt_count"])},
            )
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
        if not isinstance(state, str) or state not in {"succeeded", "failed"}:
            raise ValueError("terminal task state must be succeeded or failed")
        if not claim_token:
            raise ValueError("claim_token is required")
        if error is not None and not isinstance(error, str):
            raise ValueError("error must be a string or None")
        error = error[:500] if error is not None else None
        encoded = (
            json.dumps(result, sort_keys=True, separators=(",", ":"), allow_nan=False)
            if result is not None else None
        )
        if encoded is not None and len(encoded.encode("utf-8")) > _MAX_RESULT_BYTES:
            raise ValueError("agent task result exceeds 1 MiB")
        with self._lock, self._connection:
            cursor = self._connection.execute(
                """UPDATE omega_agent_tasks
                   SET state=?, result=?, error=?, claimed_at=NULL, claim_token=NULL,
                       updated_at=strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
                   WHERE task_id=? AND state='running' AND claim_token=?""",
                (state, encoded, error, task_id, claim_token),
            )
            if cursor.rowcount != 1:
                return None
            row = self._connection.execute(
                "SELECT * FROM omega_agent_tasks WHERE task_id=?", (task_id,)
            ).fetchone()
            self._record_event(
                task_id, str(row["tenant_id"]), str(row["owner_id"]), state,
            )
        return self._decode(row)

    def cancel_task(
        self, task_id: str, *, tenant_id: str, owner_id: str
    ) -> dict[str, Any] | None:
        """Atomically cancel a queued/running task within its owner scope.

        Clearing the claim token fences off late worker completion. A running
        worker observes the invalidated lease on its next heartbeat and stops.
        """
        if not task_id or not tenant_id or not owner_id:
            raise ValueError("task_id, tenant_id and owner_id are required")
        with self._lock, self._connection:
            cursor = self._connection.execute(
                """UPDATE omega_agent_tasks
                   SET state='cancelled', error='Cancelled by owner',
                       claimed_at=NULL, claim_token=NULL,
                       updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')
                   WHERE task_id=? AND tenant_id=? AND owner_id=?
                     AND state IN ('queued','running')""",
                (task_id, tenant_id, owner_id),
            )
            if cursor.rowcount == 0:
                return None
            row = self._connection.execute(
                "SELECT * FROM omega_agent_tasks WHERE task_id=?", (task_id,)
            ).fetchone()
            self._record_event(
                task_id, tenant_id, owner_id, "cancelled",
            )
        return self._decode(row)

    def fail_task(
        self, task_id: str, claim_token: str, error: str, *,
        retry_base_seconds: float = 2.0, retry_max_seconds: float = 300.0,
    ) -> dict[str, Any] | None:
        """Record a failed attempt and schedule bounded exponential retry."""
        if not task_id or not claim_token:
            raise ValueError("task_id and claim_token are required")
        if not isinstance(error, str):
            raise ValueError("error must be a string")
        error = error[:500]
        if (
            not isinstance(retry_base_seconds, (int, float))
            or isinstance(retry_base_seconds, bool)
            or not isinstance(retry_max_seconds, (int, float))
            or isinstance(retry_max_seconds, bool)
            or not math.isfinite(retry_base_seconds)
            or not math.isfinite(retry_max_seconds)
            or retry_base_seconds < 0
            or retry_max_seconds < retry_base_seconds
        ):
            raise ValueError("invalid retry backoff bounds")
        with self._lock, self._connection:
            row = self._connection.execute(
                """SELECT attempt_count,max_attempts FROM omega_agent_tasks
                   WHERE task_id=? AND state='running' AND claim_token=?""",
                (task_id, claim_token),
            ).fetchone()
            if row is None:
                return None
            attempts, maximum = int(row["attempt_count"]), int(row["max_attempts"])
            if attempts < maximum:
                delay = min(retry_max_seconds, retry_base_seconds * (2 ** max(0, attempts - 1)))
                cursor = self._connection.execute(
                    """UPDATE omega_agent_tasks SET state='queued', error=?,
                       claimed_at=NULL, claim_token=NULL,
                       next_run_at=strftime('%Y-%m-%dT%H:%M:%fZ','now', ?),
                       updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')
                       WHERE task_id=? AND state='running' AND claim_token=?""",
                    (error[:500], f"+{delay} seconds", task_id, claim_token),
                )
            else:
                cursor = self._connection.execute(
                    """UPDATE omega_agent_tasks SET state='failed', error=?,
                       claimed_at=NULL, claim_token=NULL, next_run_at=NULL,
                       updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')
                       WHERE task_id=? AND state='running' AND claim_token=?""",
                    (error[:500], task_id, claim_token),
                )
            if cursor.rowcount != 1:
                return None
            updated = self._connection.execute(
                "SELECT * FROM omega_agent_tasks WHERE task_id=?", (task_id,)
            ).fetchone()
            self._record_event(
                task_id, str(updated["tenant_id"]), str(updated["owner_id"]),
                "retry_scheduled" if attempts < maximum else "failed",
                {"attempt_count": attempts, "max_attempts": maximum},
            )
        return self._decode(updated)

    def recover_stale_tasks(self, stale_after_seconds: int = 900) -> int:
        if (
            not isinstance(stale_after_seconds, int)
            or isinstance(stale_after_seconds, bool)
            or not 1 <= stale_after_seconds <= 604800
        ):
            raise ValueError("stale_after_seconds must be between 1 and 604800")
        cutoff = f"-{stale_after_seconds} seconds"
        recovered = 0
        with self._lock, self._connection:
            self._connection.execute("BEGIN IMMEDIATE")
            rows = self._connection.execute(
                """SELECT task_id, tenant_id, owner_id, attempt_count, max_attempts
                   FROM omega_agent_tasks
                   WHERE state='running' AND
                     (claimed_at IS NULL OR claimed_at <
                      strftime('%Y-%m-%dT%H:%M:%fZ','now', ?))""",
                (cutoff,),
            ).fetchall()
            for row in rows:
                retry = int(row["attempt_count"]) < int(row["max_attempts"])
                state = "queued" if retry else "failed"
                error = None if retry else "Lease expired; retry limit reached"
                cursor = self._connection.execute(
                    """UPDATE omega_agent_tasks SET state=?, claimed_at=NULL,
                       claim_token=NULL, next_run_at=CASE WHEN ? THEN
                       strftime('%Y-%m-%dT%H:%M:%fZ','now') ELSE NULL END,
                       error=COALESCE(?, error),
                       updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')
                       WHERE task_id=? AND state='running'""",
                    (state, 1 if retry else 0, error, row["task_id"]),
                )
                if cursor.rowcount == 1:
                    self._record_event(
                        str(row["task_id"]), str(row["tenant_id"]), str(row["owner_id"]),
                        "lease_recovered" if retry else "failed",
                        {"attempt_count": int(row["attempt_count"]),
                         "max_attempts": int(row["max_attempts"])},
                    )
                    recovered += 1
        return recovered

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

    def get_task(
        self, task_id: str, *, tenant_id: str | None = None,
        owner_id: str | None = None,
    ) -> dict[str, Any] | None:
        query = "SELECT * FROM omega_agent_tasks WHERE task_id=?"
        params: list[Any] = [task_id]
        if tenant_id is not None:
            query += " AND tenant_id=?"
            params.append(tenant_id)
        if owner_id is not None:
            query += " AND owner_id=?"
            params.append(owner_id)
        with self._lock:
            row = self._connection.execute(query, params).fetchone()
        return self._decode(row) if row is not None else None

    def list_tasks(
        self, limit: int = 100, *, tenant_id: str | None = None,
        owner_id: str | None = None,
    ) -> list[dict[str, Any]]:
        if (
            not isinstance(limit, int)
            or isinstance(limit, bool)
            or not 1 <= limit <= 500
        ):
            raise ValueError("limit must be between 1 and 500")
        query = "SELECT * FROM omega_agent_tasks"
        clauses: list[str] = []
        params: list[Any] = []
        if tenant_id is not None:
            clauses.append("tenant_id=?")
            params.append(tenant_id)
        if owner_id is not None:
            clauses.append("owner_id=?")
            params.append(owner_id)
        if clauses:
            query += " WHERE " + " AND ".join(clauses)
        query += " ORDER BY created_at DESC, task_id DESC LIMIT ?"
        params.append(limit)
        with self._lock:
            rows = self._connection.execute(query, params).fetchall()
        return [self._decode(row) for row in rows]

    def close(self) -> None:
        with self._lock:
            self._connection.close()
