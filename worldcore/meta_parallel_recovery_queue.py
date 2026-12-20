"""Durable metadata work queue with leases, retries and dead-letter handling.

This queue stores job metadata and JSON payloads locally. It does not execute
jobs, fetch legal sources, or make legal determinations.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable


class MetaQueueError(ValueError):
    """Raised when a queue operation violates its contract."""


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _stamp(value: datetime) -> str:
    if value.tzinfo is None:
        raise MetaQueueError("timestamps must be timezone-aware")
    return value.astimezone(timezone.utc).isoformat()


def _canonical(value: Any) -> str:
    try:
        return json.dumps(value, sort_keys=True, ensure_ascii=False,
                          separators=(",", ":"), allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise MetaQueueError("payload must be finite JSON-compatible data") from exc


def _required(value: Any, field: str, limit: int = 200) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise MetaQueueError(f"{field} must contain 1..{limit} characters")
    return value.strip()


class MetaParallelRecoveryQueue:
    """SQLite-backed durable queue; claims are protected by atomic transactions."""

    def __init__(self, database_path: str | Path = "data/meta_queue.db",
                 *, max_attempts: int = 5) -> None:
        if not isinstance(max_attempts, int) or max_attempts < 1:
            raise MetaQueueError("max_attempts must be a positive integer")
        self.database_path = str(database_path)
        self.max_attempts = max_attempts
        if self.database_path == ":memory:":
            raise MetaQueueError("use a file-backed database for durable queue tests")
        Path(self.database_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("PRAGMA synchronous=FULL")
            db.executescript("""
                CREATE TABLE IF NOT EXISTS meta_queue_jobs (
                    job_id TEXT PRIMARY KEY,
                    partition_key TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    payload_sha256 TEXT NOT NULL,
                    status TEXT NOT NULL CHECK(status IN
                        ('queued','processing','completed','dead_letter')),
                    attempts INTEGER NOT NULL DEFAULT 0,
                    available_at TEXT NOT NULL,
                    lease_owner TEXT,
                    lease_until TEXT,
                    last_error TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    completed_at TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_meta_queue_ready
                    ON meta_queue_jobs(status, available_at, partition_key);
                CREATE INDEX IF NOT EXISTS idx_meta_queue_lease
                    ON meta_queue_jobs(status, lease_until);
            """)

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.database_path, timeout=30, isolation_level=None)
        db.row_factory = sqlite3.Row
        return db

    def enqueue(self, job_id: str, partition_key: str,
                payload: dict[str, Any], *,
                available_at: datetime | None = None) -> dict[str, Any]:
        job_id = _required(job_id, "job_id")
        partition_key = _required(partition_key, "partition_key", 300)
        if not isinstance(payload, dict):
            raise MetaQueueError("payload must be a JSON object")
        payload_json = _canonical(payload)
        payload_hash = hashlib.sha256(payload_json.encode("utf-8")).hexdigest()
        now = _stamp(_utcnow())
        ready = _stamp(available_at or _utcnow())
        with closing(self._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute(
                "SELECT payload_sha256, partition_key, status FROM meta_queue_jobs "
                "WHERE job_id=?", (job_id,)
            ).fetchone()
            if existing:
                db.rollback()
                if (existing["payload_sha256"] != payload_hash
                        or existing["partition_key"] != partition_key):
                    raise MetaQueueError("JOB_ID_CONFLICT")
                return {"job_id": job_id, "created": False,
                        "status": existing["status"]}
            db.execute(
                """INSERT INTO meta_queue_jobs(
                    job_id, partition_key, payload_json, payload_sha256, status,
                    attempts, available_at, created_at, updated_at
                ) VALUES (?, ?, ?, ?, 'queued', 0, ?, ?, ?)""",
                (job_id, partition_key, payload_json, payload_hash, ready, now, now),
            )
            db.commit()
        return {"job_id": job_id, "created": True, "status": "queued"}

    def enqueue_many(self, jobs: Iterable[dict[str, Any]]) -> dict[str, int]:
        created = duplicates = rejected = 0
        for item in jobs:
            try:
                result = self.enqueue(
                    item.get("job_id"), item.get("partition_key"),
                    item.get("payload"), available_at=item.get("available_at"),
                )
                created += int(result["created"])
                duplicates += int(not result["created"])
            except (MetaQueueError, AttributeError, TypeError):
                rejected += 1
        return {"created": created, "duplicates": duplicates, "rejected": rejected}

    def claim_next(self, worker_id: str, *, lease_seconds: int = 300,
                   partition_key: str | None = None,
                   now: datetime | None = None) -> dict[str, Any] | None:
        worker_id = _required(worker_id, "worker_id")
        if not isinstance(lease_seconds, int) or lease_seconds < 1:
            raise MetaQueueError("lease_seconds must be a positive integer")
        current = now or _utcnow()
        now_text = _stamp(current)
        lease_until = _stamp(current + timedelta(seconds=lease_seconds))
        with closing(self._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            query = (
                "SELECT * FROM meta_queue_jobs WHERE status='queued' "
                "AND available_at<=?"
            )
            params: list[Any] = [now_text]
            if partition_key is not None:
                query += " AND partition_key=?"
                params.append(_required(partition_key, "partition_key", 300))
            query += " ORDER BY available_at, created_at, job_id LIMIT 1"
            row = db.execute(query, params).fetchone()
            if row is None:
                db.commit()
                return None
            changed = db.execute(
                """UPDATE meta_queue_jobs SET status='processing', attempts=attempts+1,
                   lease_owner=?, lease_until=?, updated_at=?
                   WHERE job_id=? AND status='queued'""",
                (worker_id, lease_until, now_text, row["job_id"]),
            ).rowcount
            if changed != 1:
                db.rollback()
                return None
            db.commit()
            return {
                "job_id": row["job_id"], "partition_key": row["partition_key"],
                "payload": json.loads(row["payload_json"]),
                "payload_sha256": row["payload_sha256"],
                "attempts": row["attempts"] + 1,
                "lease_owner": worker_id, "lease_until": lease_until,
            }

    def complete(self, job_id: str, worker_id: str, *,
                 now: datetime | None = None) -> bool:
        job_id = _required(job_id, "job_id")
        worker_id = _required(worker_id, "worker_id")
        stamp = _stamp(now or _utcnow())
        with closing(self._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            changed = db.execute(
                """UPDATE meta_queue_jobs SET status='completed', completed_at=?,
                   updated_at=?, lease_owner=NULL, lease_until=NULL
                   WHERE job_id=? AND status='processing' AND lease_owner=?""",
                (stamp, stamp, job_id, worker_id),
            ).rowcount
            db.commit()
        return changed == 1

    def fail(self, job_id: str, worker_id: str, error: str, *,
             retry_delay_seconds: int = 0,
             now: datetime | None = None) -> str:
        job_id = _required(job_id, "job_id")
        worker_id = _required(worker_id, "worker_id")
        if not isinstance(retry_delay_seconds, int) or retry_delay_seconds < 0:
            raise MetaQueueError("retry_delay_seconds must be non-negative")
        current = now or _utcnow()
        stamp = _stamp(current)
        message = str(error)[:2000]
        with closing(self._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT attempts FROM meta_queue_jobs WHERE job_id=? "
                "AND status='processing' AND lease_owner=?",
                (job_id, worker_id),
            ).fetchone()
            if row is None:
                db.rollback()
                raise MetaQueueError("JOB_NOT_OWNED_BY_WORKER")
            terminal = row["attempts"] >= self.max_attempts
            status = "dead_letter" if terminal else "queued"
            available = _stamp(current + timedelta(seconds=retry_delay_seconds))
            db.execute(
                """UPDATE meta_queue_jobs SET status=?, available_at=?,
                   last_error=?, updated_at=?, lease_owner=NULL, lease_until=NULL
                   WHERE job_id=?""",
                (status, available, message, stamp, job_id),
            )
            db.commit()
        return status


    def reject(self, job_id: str, worker_id: str, reason: str, *,
               now: datetime | None = None) -> bool:
        """Move a permanently invalid job directly to dead-letter storage."""
        job_id = _required(job_id, "job_id")
        worker_id = _required(worker_id, "worker_id")
        stamp = _stamp(now or _utcnow())
        message = str(reason)[:2000]
        with closing(self._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            changed = db.execute(
                """UPDATE meta_queue_jobs SET status='dead_letter',
                   last_error=?, updated_at=?, lease_owner=NULL, lease_until=NULL
                   WHERE job_id=? AND status='processing' AND lease_owner=?""",
                (message, stamp, job_id, worker_id),
            ).rowcount
            db.commit()
        return changed == 1

    def recover_expired(self, *, now: datetime | None = None) -> dict[str, int]:
        current = now or _utcnow()
        stamp = _stamp(current)
        with closing(self._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            expired = db.execute(
                "SELECT job_id, attempts FROM meta_queue_jobs "
                "WHERE status='processing' AND lease_until<=?", (stamp,)
            ).fetchall()
            requeued = dead = 0
            for row in expired:
                terminal = row["attempts"] >= self.max_attempts
                status = "dead_letter" if terminal else "queued"
                db.execute(
                    """UPDATE meta_queue_jobs SET status=?, lease_owner=NULL,
                       lease_until=NULL, available_at=?, updated_at=?,
                       last_error=COALESCE(last_error, 'WORKER_LEASE_EXPIRED')
                       WHERE job_id=? AND status='processing'""",
                    (status, stamp, stamp, row["job_id"]),
                )
                if terminal:
                    dead += 1
                else:
                    requeued += 1
            db.commit()
        return {"requeued": requeued, "dead_letter": dead}

    def get(self, job_id: str) -> dict[str, Any] | None:
        job_id = _required(job_id, "job_id")
        with closing(self._connect()) as db:
            row = db.execute(
                "SELECT * FROM meta_queue_jobs WHERE job_id=?", (job_id,)
            ).fetchone()
        if row is None:
            return None
        result = dict(row)
        result["payload"] = json.loads(result.pop("payload_json"))
        return result

    def status(self) -> dict[str, int]:
        with closing(self._connect()) as db:
            rows = db.execute(
                "SELECT status, COUNT(*) AS count FROM meta_queue_jobs GROUP BY status"
            ).fetchall()
        counts = {name: 0 for name in
                  ("queued", "processing", "completed", "dead_letter")}
        counts.update({row["status"]: row["count"] for row in rows})
        counts["total"] = sum(counts.values())
        return counts
