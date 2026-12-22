"""Durable journal for bounded evolution-role tasks.

The journal stores task data and outcomes, never executable source. Recovery is
explicit because retrying a running task can repeat its side effects; handlers
must be idempotent on run_id before an operator requeues interrupted work.
"""
from __future__ import annotations

import json
import sqlite3
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock
from typing import Any, Mapping


MAX_RESULT_BYTES = 32_768
MAX_ERROR_LENGTH = 2_000


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _owner(value: str) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > 200:
        raise ValueError("owner_id must be a non-empty string of at most 200 characters")
    return value.strip()


def _json(value: Any) -> str:
    try:
        encoded = json.dumps(
            value, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
            allow_nan=False,
        )
    except (TypeError, ValueError) as exc:
        raise ValueError("journal values must be finite JSON-compatible data") from exc
    if len(encoded.encode("utf-8")) > MAX_RESULT_BYTES:
        raise ValueError("journal result exceeds the 32768-byte limit")
    return encoded


@dataclass(frozen=True)
class JournalTask:
    task_id: str
    plan_id: str
    owner_id: str
    role: str
    run_id: str
    capability: str
    payload: dict[str, Any]
    status: str
    attempts: int
    result: Any | None
    error: str | None
    updated_at: str


class EvolutionTaskJournal:
    """SQLite task journal with owner checks and explicit at-least-once recovery."""

    def __init__(self, database_path: str | Path) -> None:
        self.database_path = str(database_path)
        self._lock = RLock()
        if self.database_path != ":memory:":
            Path(self.database_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        with self._lock, self._managed_connection() as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS evolution_task_journal (
                    task_id TEXT PRIMARY KEY,
                    plan_id TEXT NOT NULL,
                    owner_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    run_id TEXT NOT NULL UNIQUE,
                    capability TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    status TEXT NOT NULL CHECK(
                        status IN ('pending', 'running', 'completed', 'failed')
                    ),
                    attempts INTEGER NOT NULL DEFAULT 0,
                    result_json TEXT,
                    error TEXT,
                    updated_at TEXT NOT NULL,
                    UNIQUE(plan_id, role)
                )
            """)
            connection.execute("""
                CREATE INDEX IF NOT EXISTS idx_evolution_task_owner_plan
                ON evolution_task_journal(owner_id, plan_id, status)
            """)

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout = 10000")
        return connection

    @staticmethod

    @contextmanager
    def _managed_connection(self):
        """Commit/rollback transactions and always close the SQLite handle."""
        with closing(self._connect()) as connection:
            with connection:
                yield connection

    def _task(row: sqlite3.Row) -> JournalTask:
        return JournalTask(
            task_id=row["task_id"],
            plan_id=row["plan_id"],
            owner_id=row["owner_id"],
            role=row["role"],
            run_id=row["run_id"],
            capability=row["capability"],
            payload=json.loads(row["payload_json"]),
            status=row["status"],
            attempts=row["attempts"],
            result=json.loads(row["result_json"]) if row["result_json"] else None,
            error=row["error"],
            updated_at=row["updated_at"],
        )

    def register_plan(self, *, plan_id: str, owner_id: str, tasks: tuple[Any, ...]) -> None:
        owner = _owner(owner_id)
        if not isinstance(plan_id, str) or not plan_id.strip() or len(plan_id) > 200:
            raise ValueError("plan_id must be a non-empty string of at most 200 characters")
        if not isinstance(tasks, (tuple, list)) or not tasks:
            raise ValueError("tasks must be a non-empty tuple or list")
        prepared = []
        seen_roles: set[str] = set()
        seen_ids: set[str] = set()
        seen_runs: set[str] = set()
        for task in tasks:
            fields = (
                getattr(task, "task_id", None), getattr(task, "role", None),
                getattr(task, "run_id", None), getattr(task, "capability", None),
                getattr(task, "payload", None),
            )
            task_id, role, run_id, capability, payload = fields
            for value, field in (
                (task_id, "task_id"), (role, "role"),
                (run_id, "run_id"), (capability, "capability"),
            ):
                if not isinstance(value, str) or not value.strip() or len(value) > 200:
                    raise ValueError(
                        f"{field} must be a non-empty string of at most 200 characters"
                    )
            if role in seen_roles or task_id in seen_ids or run_id in seen_runs:
                raise ValueError("task roles, task IDs and run IDs must be unique")
            if not isinstance(payload, Mapping):
                raise ValueError("task payload must be a mapping")
            payload_json = _json(dict(payload))
            seen_roles.add(role)
            seen_ids.add(task_id)
            seen_runs.add(run_id)
            prepared.append((task_id, plan_id, owner, role, run_id, capability,
                             payload_json, "pending", 0, _now()))
        with self._lock, self._managed_connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.executemany(
                """INSERT INTO evolution_task_journal
                (task_id, plan_id, owner_id, role, run_id, capability, payload_json,
                 status, attempts, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                prepared,
            )
            connection.commit()

    def list_tasks(self, plan_id: str, *, owner_id: str) -> list[JournalTask]:
        with self._lock, self._managed_connection() as connection:
            rows = connection.execute(
                """SELECT * FROM evolution_task_journal
                WHERE plan_id = ? AND owner_id = ? ORDER BY role""",
                (plan_id, _owner(owner_id)),
            ).fetchall()
        return [self._task(row) for row in rows]

    def claim(self, task_id: str, *, owner_id: str) -> JournalTask:
        with self._lock, self._managed_connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT * FROM evolution_task_journal WHERE task_id = ? AND owner_id = ?",
                (task_id, _owner(owner_id)),
            ).fetchone()
            if row is None:
                raise KeyError("task not found")
            if row["status"] != "pending":
                raise ValueError(f"task cannot be claimed from status {row['status']}")
            connection.execute(
                """UPDATE evolution_task_journal
                SET status = 'running', attempts = attempts + 1, updated_at = ?
                WHERE task_id = ? AND owner_id = ? AND status = 'pending'""",
                (_now(), task_id, owner_id),
            )
            updated = connection.execute(
                "SELECT * FROM evolution_task_journal WHERE task_id = ?", (task_id,)
            ).fetchone()
            connection.commit()
        return self._task(updated)

    def complete(self, task_id: str, *, owner_id: str, result: Any) -> JournalTask:
        encoded = _json(result)
        with self._lock, self._managed_connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT * FROM evolution_task_journal WHERE task_id = ? AND owner_id = ?",
                (task_id, _owner(owner_id)),
            ).fetchone()
            if row is None:
                raise KeyError("task not found")
            if row["status"] == "completed":
                if row["result_json"] != encoded:
                    raise ValueError("completed task result is immutable")
                connection.commit()
                return self._task(row)
            if row["status"] != "running":
                raise ValueError(f"task cannot complete from status {row['status']}")
            connection.execute(
                """UPDATE evolution_task_journal
                SET status = 'completed', result_json = ?, error = NULL, updated_at = ?
                WHERE task_id = ?""",
                (encoded, _now(), task_id),
            )
            updated = connection.execute(
                "SELECT * FROM evolution_task_journal WHERE task_id = ?", (task_id,)
            ).fetchone()
            connection.commit()
        return self._task(updated)

    def fail(self, task_id: str, *, owner_id: str, error: str) -> JournalTask:
        if not isinstance(error, str) or not error.strip():
            raise ValueError("error must be a non-empty string")
        safe_error = error[:MAX_ERROR_LENGTH]
        with self._lock, self._managed_connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT * FROM evolution_task_journal WHERE task_id = ? AND owner_id = ?",
                (task_id, _owner(owner_id)),
            ).fetchone()
            if row is None:
                raise KeyError("task not found")
            if row["status"] != "running":
                raise ValueError(f"task cannot fail from status {row['status']}")
            connection.execute(
                """UPDATE evolution_task_journal
                SET status = 'failed', error = ?, updated_at = ?
                WHERE task_id = ?""",
                (safe_error, _now(), task_id),
            )
            updated = connection.execute(
                "SELECT * FROM evolution_task_journal WHERE task_id = ?", (task_id,)
            ).fetchone()
            connection.commit()
        return self._task(updated)


    def retry_failed(
        self, plan_id: str, *, owner_id: str, confirm_at_least_once: bool = False
    ) -> list[JournalTask]:
        """Requeue failed tasks only after explicit at-least-once confirmation."""
        if confirm_at_least_once is not True:
            raise ValueError("explicit at-least-once retry confirmation is required")
        owner = _owner(owner_id)
        with self._lock, self._managed_connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                """UPDATE evolution_task_journal
                SET status = 'pending', error = 'retry_authorized_at_least_once',
                    updated_at = ?
                WHERE plan_id = ? AND owner_id = ? AND status = 'failed'""",
                (_now(), plan_id, owner),
            )
            rows = connection.execute(
                """SELECT * FROM evolution_task_journal
                WHERE plan_id = ? AND owner_id = ? AND status = 'pending'
                ORDER BY role""",
                (plan_id, owner),
            ).fetchall()
        return [self._task(row) for row in rows]

    def recover_interrupted(
        self, plan_id: str, *, owner_id: str, confirm_at_least_once: bool = False
    ) -> list[JournalTask]:
        """Requeue running tasks only after caller confirms possible duplicate execution."""
        if confirm_at_least_once is not True:
            raise ValueError("explicit at-least-once recovery confirmation is required")
        with self._lock, self._managed_connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            owner = _owner(owner_id)
            connection.execute(
                """UPDATE evolution_task_journal
                SET status = 'pending', error = 'requeued_after_interruption', updated_at = ?
                WHERE plan_id = ? AND owner_id = ? AND status = 'running'""",
                (_now(), plan_id, owner),
            )
            rows = connection.execute(
                """SELECT * FROM evolution_task_journal
                WHERE plan_id = ? AND owner_id = ? AND status = 'pending'
                ORDER BY role""",
                (plan_id, owner),
            ).fetchall()
            connection.commit()
        return [self._task(row) for row in rows]
