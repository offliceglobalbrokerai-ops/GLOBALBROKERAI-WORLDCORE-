"""Parallel metadata batch ingestion with durable 1,000-record checkpoints.

Preparation/validation runs concurrently. SQLite commits are serialized so that
record IDs, scope counters and checkpoint rows advance atomically.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock
from typing import Any, Iterable


class MetaBatchError(ValueError):
    """Raised for invalid batch configuration or record conflicts."""


def _canonical(value: Any) -> str:
    return json.dumps(
        value, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    )


def _required(value: Any, field: str, limit: int = 500) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise MetaBatchError(f"{field} must contain 1..{limit} characters")
    return value.strip()


def _prepare(record: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(record, dict):
        raise MetaBatchError("each record must be a dictionary")
    record_id = _required(record.get("record_id"), "record_id", 200)
    jurisdiction_id = _required(record.get("jurisdiction_id"), "jurisdiction_id", 100)
    module_id = _required(record.get("module_id"), "module_id", 100)
    schema_version = _required(record.get("schema_version"), "schema_version", 50)
    source_ref = _required(record.get("source_ref"), "source_ref", 2000)
    payload = record.get("payload")
    if not isinstance(payload, dict):
        raise MetaBatchError("payload must be a JSON object")
    try:
        payload_json = _canonical(payload)
    except (TypeError, ValueError) as exc:
        raise MetaBatchError("payload must contain JSON-compatible values") from exc
    payload_hash = hashlib.sha256(payload_json.encode("utf-8")).hexdigest()
    metadata = {
        "record_id": record_id,
        "jurisdiction_id": jurisdiction_id,
        "module_id": module_id,
        "schema_version": schema_version,
        "source_ref": source_ref,
        "payload_json": payload_json,
        "payload_sha256": payload_hash,
    }
    metadata["record_sha256"] = hashlib.sha256(
        _canonical(metadata).encode("utf-8")
    ).hexdigest()
    return metadata


class MetaParallelBatchEngine:
    """Concurrent preparation plus transactional, idempotent SQLite ingestion."""

    def __init__(
        self,
        database_path: str | Path = "data/meta_batch.db",
        *,
        checkpoint_interval: int = 1000,
        max_workers: int = 8,
    ) -> None:
        if not isinstance(checkpoint_interval, int) or checkpoint_interval < 1:
            raise MetaBatchError("checkpoint_interval must be a positive integer")
        if not isinstance(max_workers, int) or not 1 <= max_workers <= 64:
            raise MetaBatchError("max_workers must be between 1 and 64")
        self.database_path = str(database_path)
        self.checkpoint_interval = checkpoint_interval
        self.max_workers = max_workers
        self._lock = RLock()
        self._memory_connection: sqlite3.Connection | None = None
        if self.database_path == ":memory:":
            self._memory_connection = sqlite3.connect(
                ":memory:", timeout=30, check_same_thread=False
            )
            self._memory_connection.row_factory = sqlite3.Row
        else:
            Path(self.database_path).expanduser().parent.mkdir(
                parents=True, exist_ok=True
            )
        with self._lock, self._connect() as db:
            db.execute("PRAGMA foreign_keys=ON")
            if self.database_path != ":memory:":
                db.execute("PRAGMA journal_mode=WAL")
                db.execute("PRAGMA synchronous=FULL")
            db.executescript(
                """
                CREATE TABLE IF NOT EXISTS meta_batch_records (
                    record_id TEXT PRIMARY KEY,
                    jurisdiction_id TEXT NOT NULL,
                    module_id TEXT NOT NULL,
                    schema_version TEXT NOT NULL,
                    source_ref TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    payload_sha256 TEXT NOT NULL,
                    record_sha256 TEXT NOT NULL,
                    committed_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_meta_batch_scope
                    ON meta_batch_records(jurisdiction_id, module_id, committed_at);
                CREATE TABLE IF NOT EXISTS meta_batch_counters (
                    scope_type TEXT NOT NULL,
                    scope_id TEXT NOT NULL,
                    committed_unique INTEGER NOT NULL DEFAULT 0,
                    last_checkpoint_number INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY(scope_type, scope_id)
                );
                CREATE TABLE IF NOT EXISTS meta_batch_checkpoints (
                    checkpoint_id TEXT PRIMARY KEY,
                    scope_type TEXT NOT NULL,
                    scope_id TEXT NOT NULL,
                    checkpoint_number INTEGER NOT NULL,
                    threshold INTEGER NOT NULL,
                    committed_unique INTEGER NOT NULL,
                    first_record_id TEXT NOT NULL,
                    last_record_id TEXT NOT NULL,
                    previous_checkpoint_hash TEXT,
                    checkpoint_hash TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(scope_type, scope_id, checkpoint_number)
                );
                CREATE INDEX IF NOT EXISTS idx_meta_batch_checkpoint_scope
                    ON meta_batch_checkpoints(scope_type, scope_id, checkpoint_number);
                """
            )

    def _connect(self) -> sqlite3.Connection:
        if self._memory_connection is not None:
            return self._memory_connection
        db = sqlite3.connect(self.database_path, timeout=30)
        db.row_factory = sqlite3.Row
        return db

    @staticmethod
    def _scopes(record: dict[str, Any]) -> tuple[tuple[str, str], ...]:
        return (
            ("global", "GLOBAL"),
            ("jurisdiction", record["jurisdiction_id"]),
            ("module", record["module_id"]),
            ("jurisdiction_module",
             record["jurisdiction_id"] + "::" + record["module_id"]),
        )

    def _advance_scope(
        self, db: sqlite3.Connection, scope_type: str, scope_id: str,
        record_id: str, committed_at: str,
    ) -> int:
        db.execute(
            """INSERT INTO meta_batch_counters(scope_type, scope_id, committed_unique)
            VALUES (?, ?, 1)
            ON CONFLICT(scope_type, scope_id) DO UPDATE SET
            committed_unique = committed_unique + 1""",
            (scope_type, scope_id),
        )
        counter = db.execute(
            """SELECT committed_unique, last_checkpoint_number
            FROM meta_batch_counters WHERE scope_type=? AND scope_id=?""",
            (scope_type, scope_id),
        ).fetchone()
        total = counter["committed_unique"]
        last_number = counter["last_checkpoint_number"]
        made = 0
        while total >= (last_number + 1) * self.checkpoint_interval:
            number = last_number + 1
            first = db.execute(
                """SELECT record_id FROM meta_batch_records
                WHERE (? = 'global' OR
                    (? = 'jurisdiction' AND jurisdiction_id = ?) OR
                    (? = 'module' AND module_id = ?) OR
                    (? = 'jurisdiction_module'
                        AND jurisdiction_id || '::' || module_id = ?))
                ORDER BY rowid LIMIT 1 OFFSET ?""",
                (scope_type, scope_type, scope_id, scope_type, scope_id,
                 scope_type, scope_id,
                 (number - 1) * self.checkpoint_interval),
            ).fetchone()
            prior = db.execute(
                """SELECT checkpoint_hash FROM meta_batch_checkpoints
                WHERE scope_type=? AND scope_id=?
                ORDER BY checkpoint_number DESC LIMIT 1""",
                (scope_type, scope_id),
            ).fetchone()
            previous_hash = prior["checkpoint_hash"] if prior else None
            checkpoint_id = f"{scope_type}:{scope_id}:{number}"
            checkpoint_data = {
                "checkpoint_id": checkpoint_id,
                "scope_type": scope_type,
                "scope_id": scope_id,
                "checkpoint_number": number,
                "threshold": self.checkpoint_interval,
                "committed_unique": number * self.checkpoint_interval,
                "first_record_id": first["record_id"] if first else record_id,
                "last_record_id": record_id,
                "previous_checkpoint_hash": previous_hash,
                "created_at": committed_at,
            }
            digest = hashlib.sha256(
                _canonical(checkpoint_data).encode("utf-8")
            ).hexdigest()
            db.execute(
                """INSERT INTO meta_batch_checkpoints(
                    checkpoint_id, scope_type, scope_id, checkpoint_number,
                    threshold, committed_unique, first_record_id, last_record_id,
                    previous_checkpoint_hash, checkpoint_hash, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    checkpoint_id, scope_type, scope_id, number,
                    self.checkpoint_interval, number * self.checkpoint_interval,
                    checkpoint_data["first_record_id"], record_id,
                    previous_hash, digest, committed_at,
                ),
            )
            last_number = number
            made += 1
        db.execute(
            """UPDATE meta_batch_counters SET last_checkpoint_number=?
            WHERE scope_type=? AND scope_id=?""",
            (last_number, scope_type, scope_id),
        )
        return made

    def ingest(
        self, records: Iterable[dict[str, Any]], *, workers: int | None = None
    ) -> dict[str, Any]:
        worker_count = workers or self.max_workers
        if not isinstance(worker_count, int) or not 1 <= worker_count <= 64:
            raise MetaBatchError("workers must be between 1 and 64")
        received_count = 0
        prepared_count = 0
        committed = 0
        duplicates = 0
        rejected = 0
        checkpoints_created = 0
        errors: list[dict[str, str]] = []
        seen_in_batch: dict[str, str] = {}

        def batches(items: Iterable[dict[str, Any]], size: int = 500):
            batch = []
            for item in items:
                batch.append(item)
                if len(batch) >= size:
                    yield batch
                    batch = []
            if batch:
                yield batch

        with ThreadPoolExecutor(max_workers=worker_count) as pool:
            for incoming in batches(records):
                received_count += len(incoming)
                futures = [pool.submit(_prepare, item) for item in incoming]
                for future in futures:
                    try:
                        item = future.result()
                    except Exception as exc:
                        rejected += 1
                        errors.append({
                            "code": "RECORD_VALIDATION_FAILED",
                            "detail": str(exc)[:1000],
                        })
                        continue
                    prepared_count += 1
                    prior_hash = seen_in_batch.get(item["record_id"])
                    if prior_hash is not None:
                        if prior_hash != item["record_sha256"]:
                            rejected += 1
                            errors.append({
                                "code": "DUPLICATE_ID_CONFLICT",
                                "detail": item["record_id"],
                            })
                        else:
                            duplicates += 1
                        continue
                    seen_in_batch[item["record_id"]] = item["record_sha256"]
                    committed_at = datetime.now(timezone.utc).isoformat()
                    with self._lock, self._connect() as db:
                        db.execute("BEGIN IMMEDIATE")
                        existing = db.execute(
                            "SELECT record_sha256 FROM meta_batch_records WHERE record_id=?",
                            (item["record_id"],),
                        ).fetchone()
                        if existing:
                            if existing["record_sha256"] == item["record_sha256"]:
                                duplicates += 1
                            else:
                                rejected += 1
                                errors.append({
                                    "code": "PERSISTED_ID_CONFLICT",
                                    "detail": item["record_id"],
                                })
                            db.rollback()
                            continue
                        db.execute(
                            """INSERT INTO meta_batch_records(
                                record_id, jurisdiction_id, module_id, schema_version,
                                source_ref, payload_json, payload_sha256, record_sha256,
                                committed_at
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                            (
                                item["record_id"], item["jurisdiction_id"],
                                item["module_id"], item["schema_version"],
                                item["source_ref"], item["payload_json"],
                                item["payload_sha256"], item["record_sha256"],
                                committed_at,
                            ),
                        )
                        for scope_type, scope_id in self._scopes(item):
                            checkpoints_created += self._advance_scope(
                                db, scope_type, scope_id,
                                item["record_id"], committed_at,
                            )
                        db.commit()
                        committed += 1
        status = self.status()
        return {
            "received_records": received_count,
            "prepared_records": prepared_count,
            "committed_unique_records": committed,
            "duplicate_records": duplicates,
            "rejected_records": rejected,
            "checkpoints_created": checkpoints_created,
            "worker_count": worker_count,
            "checkpoint_interval": self.checkpoint_interval,
            "total_committed_unique_records": status["committed_unique_records"],
            "errors": errors,
            "durable": True,
            "legal_content_verified": False,
        }

    def status(self) -> dict[str, Any]:
        with self._lock, self._connect() as db:
            total = db.execute(
                "SELECT COUNT(*) FROM meta_batch_records"
            ).fetchone()[0]
            checkpoints = db.execute(
                "SELECT COUNT(*) FROM meta_batch_checkpoints"
            ).fetchone()[0]
            scopes = db.execute(
                "SELECT scope_type, scope_id, committed_unique, last_checkpoint_number "
                "FROM meta_batch_counters ORDER BY scope_type, scope_id"
            ).fetchall()
        return {
            "committed_unique_records": total,
            "checkpoint_count": checkpoints,
            "scopes": [dict(row) for row in scopes],
            "record_integrity_verified": False,
            "legal_content_verified": False,
        }

    def verify_checkpoints(self) -> dict[str, Any]:
        with self._lock, self._connect() as db:
            rows = db.execute(
                "SELECT * FROM meta_batch_checkpoints "
                "ORDER BY scope_type, scope_id, checkpoint_number"
            ).fetchall()
            counters = db.execute(
                "SELECT * FROM meta_batch_counters"
            ).fetchall()
        findings = []
        previous: dict[tuple[str, str], str | None] = {}
        for row in rows:
            key = (row["scope_type"], row["scope_id"])
            expected_previous = previous.get(key)
            data = {
                "checkpoint_id": row["checkpoint_id"],
                "scope_type": row["scope_type"],
                "scope_id": row["scope_id"],
                "checkpoint_number": row["checkpoint_number"],
                "threshold": row["threshold"],
                "committed_unique": row["committed_unique"],
                "first_record_id": row["first_record_id"],
                "last_record_id": row["last_record_id"],
                "previous_checkpoint_hash": row["previous_checkpoint_hash"],
                "created_at": row["created_at"],
            }
            digest = hashlib.sha256(_canonical(data).encode("utf-8")).hexdigest()
            if row["previous_checkpoint_hash"] != expected_previous:
                findings.append({
                    "checkpoint_id": row["checkpoint_id"],
                    "code": "CHECKPOINT_CHAIN_MISMATCH",
                })
            if digest != row["checkpoint_hash"]:
                findings.append({
                    "checkpoint_id": row["checkpoint_id"],
                    "code": "CHECKPOINT_HASH_MISMATCH",
                })
            previous[key] = row["checkpoint_hash"]
        counter_map = {
            (row["scope_type"], row["scope_id"]): row for row in counters
        }
        for key, row in counter_map.items():
            expected = row["committed_unique"] // self.checkpoint_interval
            if row["last_checkpoint_number"] != expected:
                findings.append({
                    "checkpoint_id": f"{key[0]}:{key[1]}",
                    "code": "CHECKPOINT_COUNTER_MISMATCH",
                })
        return {
            "checkpoint_count": len(rows),
            "finding_count": len(findings),
            "findings": findings,
            "checkpoint_integrity_verified": bool(rows) and not findings,
        }
