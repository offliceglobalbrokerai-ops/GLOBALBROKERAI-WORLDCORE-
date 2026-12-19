"""SQLite-backed leased execution queue for cooperating kernel workers.

The queue provides atomic claims, lease renewal, idempotent enqueue, and
owner-token-guarded completion. It stores JSON task payloads, never executable
code. SQLite is suitable for a shared local filesystem, not a general
multi-region distributed database.
"""
from __future__ import annotations

import hashlib
from contextlib import closing
import json
import re
import sqlite3
import time
from pathlib import Path
from typing import Any, Callable


class DistributedQueueError(ValueError):
    """Invalid queue operation or task evidence."""


class LeaseLostError(DistributedQueueError):
    """The worker no longer owns the task lease."""


_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")


def _canonical(value: object) -> str:
    try:
        return json.dumps(value, sort_keys=True, separators=(",", ":"),
                          ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise DistributedQueueError("task data must be finite JSON-compatible data") from exc


class DistributedExecutionQueue:
    """Atomic SQLite task queue with expiring worker leases."""

    def __init__(self, database_path: str | Path, *,
                 clock: Callable[[], float] = time.time,
                 max_payload_bytes: int = 1_048_576) -> None:
        if isinstance(max_payload_bytes, bool) or not isinstance(max_payload_bytes, int) or max_payload_bytes <= 0:
            raise ValueError("max_payload_bytes must be a positive integer")
        self.database_path = str(database_path)
        self.clock = clock
        self.max_payload_bytes = max_payload_bytes
        if self.database_path != ":memory:":
            Path(self.database_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=30, isolation_level=None)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout = 30000")
        connection.execute("PRAGMA foreign_keys = ON")
        if self.database_path != ":memory:":
            connection.execute("PRAGMA journal_mode = WAL")
            connection.execute("PRAGMA synchronous = FULL")
        return connection

    def _initialize(self) -> None:
        with closing(self._connect()) as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS distributed_tasks (
                    task_id TEXT PRIMARY KEY,
                    tenant_id TEXT NOT NULL,
                    task_type TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    payload_sha256 TEXT NOT NULL,
                    status TEXT NOT NULL CHECK(status IN ('queued','running','succeeded','failed')),
                    attempts INTEGER NOT NULL DEFAULT 0,
                    max_attempts INTEGER NOT NULL,
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL,
                    available_at REAL NOT NULL,
                    worker_id TEXT,
                    lease_token TEXT,
                    lease_expires_at REAL,
                    result TEXT,
                    error_code TEXT
                )
            """)
            db.execute("CREATE INDEX IF NOT EXISTS idx_distributed_tasks_claim ON distributed_tasks(status, available_at, created_at)")
            db.execute("CREATE INDEX IF NOT EXISTS idx_distributed_tasks_lease ON distributed_tasks(status, lease_expires_at)")

    @staticmethod
    def _validate_id(value: str, name: str) -> None:
        if not isinstance(value, str) or not _ID.fullmatch(value):
            raise DistributedQueueError(f"{name} must be a canonical identifier")

    def enqueue(self, *, task_id: str, tenant_id: str, task_type: str,
                payload: dict[str, Any], max_attempts: int = 3,
                available_at: float | None = None) -> dict[str, Any]:
        self._validate_id(task_id, "task_id")
        self._validate_id(tenant_id, "tenant_id")
        self._validate_id(task_type, "task_type")
        if not isinstance(payload, dict):
            raise DistributedQueueError("payload must be a JSON object")
        if isinstance(max_attempts, bool) or not isinstance(max_attempts, int) or max_attempts <= 0:
            raise DistributedQueueError("max_attempts must be a positive integer")
        encoded = _canonical(payload)
        if len(encoded.encode("utf-8")) > self.max_payload_bytes:
            raise DistributedQueueError("task payload exceeds configured byte limit")
        digest = hashlib.sha256(encoded.encode("utf-8")).hexdigest()
        now = float(self.clock())
        ready = now if available_at is None else float(available_at)
        with closing(self._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute("SELECT * FROM distributed_tasks WHERE task_id=?", (task_id,)).fetchone()
            if existing is not None:
                if existing["payload_sha256"] != digest or existing["tenant_id"] != tenant_id or existing["task_type"] != task_type:
                    raise DistributedQueueError("task_id already exists with different task content")
                db.commit()
                return self._public(existing)
            db.execute("""
                INSERT INTO distributed_tasks
                (task_id,tenant_id,task_type,payload,payload_sha256,status,max_attempts,created_at,updated_at,available_at)
                VALUES (?,?,?,?,?,'queued',?,?,?,?)
            """,
                (task_id, tenant_id, task_type, encoded, digest, max_attempts, now, now, ready))
            db.commit()
        return self.get(task_id)

    def claim(self, *, worker_id: str, lease_seconds: float = 30.0) -> dict[str, Any] | None:
        self._validate_id(worker_id, "worker_id")
        if isinstance(lease_seconds, bool) or not isinstance(lease_seconds, (int, float)) or lease_seconds <= 0:
            raise DistributedQueueError("lease_seconds must be positive")
        now = float(self.clock())
        with closing(self._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            # Expired work is requeued unless its retry budget is exhausted.
            db.execute("""
                UPDATE distributed_tasks
                SET status=CASE WHEN attempts >= max_attempts THEN 'failed' ELSE 'queued' END,
                    worker_id=NULL, lease_token=NULL, lease_expires_at=NULL,
                    error_code=CASE WHEN attempts >= max_attempts THEN 'lease_expired_retry_limit' ELSE error_code END,
                    updated_at=?
                WHERE status='running' AND lease_expires_at <= ?
            """, (now, now))
            row = db.execute("""
                SELECT * FROM distributed_tasks
                WHERE status='queued' AND available_at <= ? AND attempts < max_attempts
                ORDER BY available_at, created_at, task_id LIMIT 1
            """, (now,)).fetchone()
            if row is None:
                db.commit()
                return None
            token = hashlib.sha256(
                f"{worker_id}:{row['task_id']}:{row['attempts'] + 1}:{now}:{row['payload_sha256']}".encode()
            ).hexdigest()
            expires = now + float(lease_seconds)
            db.execute("""
                UPDATE distributed_tasks SET status='running', attempts=attempts+1,
                    worker_id=?, lease_token=?, lease_expires_at=?, updated_at=?
                WHERE task_id=? AND status='queued'
            """, (worker_id, token, expires, now, row["task_id"]))
            db.commit()
        claimed = self.get(row["task_id"])
        claimed["lease_token"] = token
        return claimed

    def heartbeat(self, task_id: str, *, worker_id: str, lease_token: str,
                  lease_seconds: float = 30.0) -> float:
        self._validate_id(task_id, "task_id")
        self._validate_id(worker_id, "worker_id")
        if isinstance(lease_seconds, bool) or not isinstance(lease_seconds, (int, float)) or lease_seconds <= 0:
            raise DistributedQueueError("lease_seconds must be positive")
        now = float(self.clock())
        expires = now + float(lease_seconds)
        with closing(self._connect()) as db:
            cursor = db.execute("""
                UPDATE distributed_tasks SET lease_expires_at=?, updated_at=?
                WHERE task_id=? AND status='running' AND worker_id=? AND lease_token=? AND lease_expires_at > ?
            """, (expires, now, task_id, worker_id, lease_token, now))
            if cursor.rowcount != 1:
                raise LeaseLostError("task lease is missing, expired, or owned by another worker")
        return expires

    def complete(self, task_id: str, *, worker_id: str, lease_token: str,
                 result: dict[str, Any]) -> dict[str, Any]:
        return self._finish(task_id, worker_id, lease_token, "succeeded", result=result)

    def fail(self, task_id: str, *, worker_id: str, lease_token: str,
             error_code: str, retry_delay: float = 0.0) -> dict[str, Any]:
        self._validate_id(error_code, "error_code")
        if isinstance(retry_delay, bool) or not isinstance(retry_delay, (int, float)) or retry_delay < 0:
            raise DistributedQueueError("retry_delay must be non-negative")
        self._validate_id(task_id, "task_id")
        self._validate_id(worker_id, "worker_id")
        now = float(self.clock())
        with closing(self._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM distributed_tasks WHERE task_id=?", (task_id,)).fetchone()
            self._assert_owner(row, worker_id, lease_token, now)
            retry = row["attempts"] < row["max_attempts"]
            status = "queued" if retry else "failed"
            db.execute("""
                UPDATE distributed_tasks SET status=?, error_code=?, worker_id=NULL,
                    lease_token=NULL, lease_expires_at=NULL, available_at=?, updated_at=?
                WHERE task_id=?
            """, (status, error_code, now + float(retry_delay), now, task_id))
            db.commit()
        return self.get(task_id)

    def _finish(self, task_id: str, worker_id: str, lease_token: str,
                status: str, *, result: dict[str, Any]) -> dict[str, Any]:
        self._validate_id(task_id, "task_id")
        self._validate_id(worker_id, "worker_id")
        if not isinstance(result, dict):
            raise DistributedQueueError("result must be a JSON object")
        encoded = _canonical(result)
        if len(encoded.encode("utf-8")) > self.max_payload_bytes:
            raise DistributedQueueError("result exceeds configured byte limit")
        now = float(self.clock())
        with closing(self._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM distributed_tasks WHERE task_id=?", (task_id,)).fetchone()
            self._assert_owner(row, worker_id, lease_token, now)
            db.execute("""
                UPDATE distributed_tasks SET status=?, result=?, worker_id=NULL,
                    lease_token=NULL, lease_expires_at=NULL, updated_at=? WHERE task_id=?
            """, (status, encoded, now, task_id))
            db.commit()
        return self.get(task_id)

    @staticmethod
    def _assert_owner(row: sqlite3.Row | None, worker_id: str,
                      lease_token: str, now: float) -> None:
        if (row is None or row["status"] != "running" or row["worker_id"] != worker_id
                or row["lease_token"] != lease_token or row["lease_expires_at"] is None
                or row["lease_expires_at"] <= now):
            raise LeaseLostError("task lease is missing, expired, or owned by another worker")

    def get(self, task_id: str) -> dict[str, Any]:
        self._validate_id(task_id, "task_id")
        with closing(self._connect()) as db:
            row = db.execute("SELECT * FROM distributed_tasks WHERE task_id=?", (task_id,)).fetchone()
        if row is None:
            raise DistributedQueueError("unknown task_id")
        return self._public(row)

    def snapshot(self) -> dict[str, int]:
        with closing(self._connect()) as db:
            rows = db.execute("SELECT status, COUNT(*) AS count FROM distributed_tasks GROUP BY status").fetchall()
        counts = {row["status"]: int(row["count"]) for row in rows}
        return {key: counts.get(key, 0) for key in ("queued", "running", "succeeded", "failed")}

    @staticmethod
    def _public(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "task_id": row["task_id"], "tenant_id": row["tenant_id"],
            "task_type": row["task_type"], "payload": json.loads(row["payload"]),
            "payload_sha256": row["payload_sha256"], "status": row["status"],
            "attempts": row["attempts"], "max_attempts": row["max_attempts"],
            "created_at": row["created_at"], "updated_at": row["updated_at"],
            "available_at": row["available_at"], "worker_id": row["worker_id"],
            "lease_expires_at": row["lease_expires_at"],
            "result": json.loads(row["result"]) if row["result"] is not None else None,
            "error_code": row["error_code"],
        }
