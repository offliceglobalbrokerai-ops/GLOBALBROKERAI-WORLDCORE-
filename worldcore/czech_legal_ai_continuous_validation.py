"""Streaming continuous validation ledger for Czech legal AI records.

Processes caller-supplied records in bounded batches. Synthetic fixtures are not
legal sources; this module never fetches, interprets, or certifies legal content.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from contextlib import closing
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any

class CzechLegalAIContinuousValidationError(ValueError):
    """Invalid batch configuration or record envelope."""

class CzechLegalAIContinuousValidator:
    SCHEMA_ID = "GLOBALBROKERAI-CZ-LEGAL-AI-CONTINUOUS-VALIDATION"
    SCHEMA_VERSION = "1.0.0"
    MAX_BATCH_SIZE = 500000
    STATUSES = {"received", "validated", "quarantined"}

    def __init__(self, database: str | Path = ":memory:", batch_size: int = 1000):
        if type(batch_size) is not int or not 1 <= batch_size <= self.MAX_BATCH_SIZE:
            raise CzechLegalAIContinuousValidationError("batch_size must be 1..500000")
        self.database = str(database)
        self.batch_size = batch_size
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database)
        connection.row_factory = sqlite3.Row
        return connection

    def _initialize(self) -> None:
        with closing(self._connect()) as db, db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS validation_records (
                    record_id TEXT PRIMARY KEY,
                    record_type TEXT NOT NULL,
                    jurisdiction_id TEXT NOT NULL,
                    source_ref TEXT NOT NULL,
                    payload_sha256 TEXT NOT NULL,
                    status TEXT NOT NULL,
                    reason TEXT,
                    created_at TEXT NOT NULL
                )
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS validation_quarantine (
                    quarantine_id TEXT PRIMARY KEY,
                    record_id TEXT,
                    reason TEXT NOT NULL,
                    raw_sha256 TEXT NOT NULL,
                    batch_id TEXT NOT NULL
                )
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS validation_batches (
                    batch_id TEXT PRIMARY KEY,
                    batch_sha256 TEXT NOT NULL,
                    received_count INTEGER NOT NULL,
                    validated_count INTEGER NOT NULL,
                    quarantined_count INTEGER NOT NULL,
                    first_record_id TEXT,
                    last_record_id TEXT
                )
            """)

    @staticmethod
    def _canonical(value: Any) -> bytes:
        try:
            return json.dumps(value, sort_keys=True, separators=(",", ":"),
                              ensure_ascii=False, allow_nan=False).encode("utf-8")
        except (TypeError, ValueError) as exc:
            raise CzechLegalAIContinuousValidationError("payload is not finite JSON") from exc

    @classmethod
    def _validate(cls, record: Any) -> tuple[dict[str, Any] | None, str | None]:
        if not isinstance(record, dict):
            return None, "record_not_object"
        required = ("record_id", "record_type", "jurisdiction_id", "source_ref",
                    "payload", "created_at")
        for field in required:
            value = record.get(field)
            if not isinstance(value, str) or not value.strip():
                if field == "payload":
                    break
                return None, "missing_or_invalid_" + field
        if not isinstance(record.get("payload"), (dict, list, str, int, float, bool, type(None))):
            return None, "invalid_payload_type"
        try:
            payload = cls._canonical(record["payload"])
        except CzechLegalAIContinuousValidationError:
            return None, "payload_not_finite_json"
        normalized = {
            "record_id": record["record_id"].strip(),
            "record_type": record["record_type"].strip(),
            "jurisdiction_id": record["jurisdiction_id"].strip().upper(),
            "source_ref": record["source_ref"].strip(),
            "payload_sha256": hashlib.sha256(payload).hexdigest(),
            "created_at": record["created_at"].strip(),
        }
        if len(normalized["record_id"]) > 256 or len(normalized["source_ref"]) > 2048:
            return None, "field_length_exceeded"
        return normalized, None

    def ingest(self, records: Iterable[dict[str, Any]], batch_id: str) -> dict[str, Any]:
        if not isinstance(batch_id, str) or not batch_id.strip():
            raise CzechLegalAIContinuousValidationError("batch_id is required")
        batch_id = batch_id.strip()
        received = validated = quarantined = 0
        batch_hasher = hashlib.sha256()
        first_id = last_id = None

        def chunks(source: Iterable[dict[str, Any]]) -> Iterator[list[Any]]:
            chunk: list[Any] = []
            for item in source:
                if received + len(chunk) >= self.batch_size:
                    raise CzechLegalAIContinuousValidationError('batch exceeds configured maximum record count')
                chunk.append(item)
                if len(chunk) >= min(self.batch_size, 1000):
                    yield chunk
                    chunk = []
            if chunk:
                yield chunk

        with closing(self._connect()) as db, db:
            if db.execute("SELECT 1 FROM validation_batches WHERE batch_id=?", (batch_id,)).fetchone():
                raise CzechLegalAIContinuousValidationError("batch_id already exists")
            for chunk in chunks(records):
                seen_chunk: set[str] = set()
                rows = []
                quarantine_rows = []
                for item in chunk:
                    received += 1
                    normalized, error = self._validate(item)
                    try:
                        raw = self._canonical(item)
                    except CzechLegalAIContinuousValidationError:
                        raw = repr(item).encode("utf-8", errors="backslashreplace")
                    raw_sha = hashlib.sha256(raw).hexdigest()
                    batch_hasher.update(len(raw).to_bytes(8, "big"))
                    batch_hasher.update(raw)
                    record_id = normalized["record_id"] if normalized else (
                        item.get("record_id") if isinstance(item, dict) else None
                    )
                    if normalized and record_id in seen_chunk:
                        error = "duplicate_record_id_in_batch"
                    if normalized:
                        seen_chunk.add(record_id)
                    if normalized and not error:
                        exists = db.execute(
                            "SELECT 1 FROM validation_records WHERE record_id=?",
                            (record_id,)
                        ).fetchone()
                        if exists:
                            error = "record_id_already_ingested"
                    if error:
                        quarantined += 1
                        quarantine_rows.append((
                            hashlib.sha256((batch_id + str(received) + raw_sha).encode()).hexdigest(),
                            record_id, error, raw_sha, batch_id
                        ))
                        continue
                    rows.append((record_id, normalized["record_type"],
                        normalized["jurisdiction_id"], normalized["source_ref"],
                        normalized["payload_sha256"], "validated", None,
                        normalized["created_at"]))
                    validated += 1
                    first_id = first_id or record_id
                    last_id = record_id
                db.executemany("""
                    INSERT INTO validation_records
                    (record_id,record_type,jurisdiction_id,source_ref,payload_sha256,
                     status,reason,created_at) VALUES (?,?,?,?,?,?,?,?)
                """, rows)
                db.executemany("""
                    INSERT INTO validation_quarantine
                    (quarantine_id,record_id,reason,raw_sha256,batch_id)
                    VALUES (?,?,?,?,?)
                """, quarantine_rows)
            batch_hash = batch_hasher.hexdigest()
            db.execute("""
                INSERT INTO validation_batches
                (batch_id,batch_sha256,received_count,validated_count,
                 quarantined_count,first_record_id,last_record_id)
                VALUES (?,?,?,?,?,?,?)
            """, (batch_id,batch_hash,received,validated,quarantined,first_id,last_id))
        return {
            "schema_id": self.SCHEMA_ID, "schema_version": self.SCHEMA_VERSION,
            "batch_id": batch_id, "batch_sha256": batch_hash,
            "received_count": received, "validated_count": validated,
            "quarantined_count": quarantined, "first_record_id": first_id,
            "last_record_id": last_id, "legal_content_verified": False,
            "legal_validity_verified": False, "source_authenticity_verified": False,
        }

    def status(self) -> dict[str, int]:
        with closing(self._connect()) as db:
            validated = db.execute(
                "SELECT COUNT(*) FROM validation_records WHERE status='validated'"
            ).fetchone()[0]
            quarantined = db.execute(
                "SELECT COUNT(*) FROM validation_quarantine"
            ).fetchone()[0]
            batches = db.execute("SELECT COUNT(*) FROM validation_batches").fetchone()[0]
        return {"validated": validated, "quarantined": quarantined, "batches": batches}

    def get_batch(self, batch_id: str) -> dict[str, Any] | None:
        with closing(self._connect()) as db:
            row = db.execute("SELECT * FROM validation_batches WHERE batch_id=?",
                             (batch_id,)).fetchone()
        return dict(row) if row else None
