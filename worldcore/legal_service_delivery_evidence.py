"""Evidence-backed register of service and delivery events.

This module stores delivery evidence and timestamps. It does not determine
whether service was legally effective or when a statutory period begins.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class ServiceEvidenceError(ValueError):
    """Raised when service or delivery evidence is invalid."""


@dataclass(frozen=True)
class ServiceRecord:
    service_id: str
    jurisdiction_id: str
    proceeding_id: str
    document_ref: str
    document_sha256: str
    recipient_ref: str
    delivery_channel: str
    originating_authority: str
    source_ref: str
    source_sha256: str
    source_excerpt: str
    reviewed_by: str
    reviewed_at: datetime
    notes: str | None = None


@dataclass(frozen=True)
class ServiceEvent:
    event_id: str
    service_id: str
    event_type: str
    occurred_at: datetime
    recorded_at: datetime
    channel_reference: str
    source_ref: str
    source_sha256: str
    source_excerpt: str
    reviewed_by: str
    reviewed_at: datetime
    metadata: dict[str, Any] | None = None


def _timestamp(value: datetime, field: str) -> str:
    if not isinstance(value, datetime) or value.tzinfo is None:
        raise ServiceEvidenceError(f"{field} must be timezone-aware")
    if value.utcoffset() is None:
        raise ServiceEvidenceError(f"{field} must be timezone-aware")
    return value.astimezone(timezone.utc).isoformat()


def _required(value: str, field: str, limit: int = 4000) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ServiceEvidenceError(f"{field} must contain 1..{limit} characters")
    return value.strip()


def _digest(value: str, field: str) -> str:
    if not isinstance(value, str) or len(value) != 64:
        raise ServiceEvidenceError(f"{field} must be a SHA-256 digest")
    try:
        int(value, 16)
    except ValueError as exc:
        raise ServiceEvidenceError(f"{field} must be hexadecimal") from exc
    return value.lower()


class LegalServiceDeliveryEvidenceEngine:
    """Append-only service records and evidence-linked delivery events."""

    CHANNELS = {
        "data_box", "postal_registered", "postal_standard", "personal_service",
        "court_portal", "electronic_mail", "public_notice", "other",
    }
    EVENT_TYPES = {
        "prepared", "dispatched", "submitted", "accepted_by_system",
        "made_available", "opened", "delivered", "refused", "unclaimed",
        "returned", "failed", "corrected", "other",
    }

    def __init__(self, database: str | Path = ":memory:") -> None:
        self.database = str(database)
        self._memory_connection = None
        if self.database == ":memory:":
            self._memory_connection = sqlite3.connect(":memory:")
            self._memory_connection.row_factory = sqlite3.Row
            self._memory_connection.execute("PRAGMA foreign_keys = ON")
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        if self._memory_connection is not None:
            return self._memory_connection
        db = sqlite3.connect(self.database)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        return db

    def _initialize(self) -> None:
        with self._connect() as db:
            db.executescript(
                """
                CREATE TABLE IF NOT EXISTS legal_service_records (
                    service_id TEXT PRIMARY KEY,
                    jurisdiction_id TEXT NOT NULL,
                    proceeding_id TEXT NOT NULL,
                    document_ref TEXT NOT NULL,
                    document_sha256 TEXT NOT NULL,
                    recipient_ref TEXT NOT NULL,
                    delivery_channel TEXT NOT NULL,
                    originating_authority TEXT NOT NULL,
                    source_ref TEXT NOT NULL,
                    source_sha256 TEXT NOT NULL,
                    source_excerpt TEXT NOT NULL,
                    reviewed_by TEXT NOT NULL,
                    reviewed_at TEXT NOT NULL,
                    notes TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_service_proceeding
                    ON legal_service_records(jurisdiction_id, proceeding_id);
                CREATE TABLE IF NOT EXISTS legal_service_events (
                    event_id TEXT PRIMARY KEY,
                    service_id TEXT NOT NULL REFERENCES legal_service_records(service_id),
                    event_type TEXT NOT NULL,
                    occurred_at TEXT NOT NULL,
                    recorded_at TEXT NOT NULL,
                    channel_reference TEXT NOT NULL,
                    source_ref TEXT NOT NULL,
                    source_sha256 TEXT NOT NULL,
                    source_excerpt TEXT NOT NULL,
                    reviewed_by TEXT NOT NULL,
                    reviewed_at TEXT NOT NULL,
                    metadata TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_service_events_timeline
                    ON legal_service_events(service_id, occurred_at, event_id);
                CREATE TRIGGER IF NOT EXISTS trg_service_records_no_update
                BEFORE UPDATE ON legal_service_records
                BEGIN
                    SELECT RAISE(ABORT, 'service records are append-only');
                END;
                CREATE TRIGGER IF NOT EXISTS trg_service_records_no_delete
                BEFORE DELETE ON legal_service_records
                BEGIN
                    SELECT RAISE(ABORT, 'service records are append-only');
                END;
                CREATE TRIGGER IF NOT EXISTS trg_service_events_no_update
                BEFORE UPDATE ON legal_service_events
                BEGIN
                    SELECT RAISE(ABORT, 'service events are append-only');
                END;
                CREATE TRIGGER IF NOT EXISTS trg_service_events_no_delete
                BEFORE DELETE ON legal_service_events
                BEGIN
                    SELECT RAISE(ABORT, 'service events are append-only');
                END;
                """
            )

    def add_service(self, item: ServiceRecord) -> ServiceRecord:
        if item.delivery_channel not in self.CHANNELS:
            raise ServiceEvidenceError("Unsupported delivery_channel")
        values = (
            _required(item.service_id, "service_id", 200),
            _required(item.jurisdiction_id, "jurisdiction_id", 200),
            _required(item.proceeding_id, "proceeding_id", 300),
            _required(item.document_ref, "document_ref", 1000),
            _digest(item.document_sha256, "document_sha256"),
            _required(item.recipient_ref, "recipient_ref", 500),
            item.delivery_channel,
            _required(item.originating_authority, "originating_authority", 500),
            _required(item.source_ref, "source_ref", 1000),
            _digest(item.source_sha256, "source_sha256"),
            _required(item.source_excerpt, "source_excerpt", 20000),
            _required(item.reviewed_by, "reviewed_by", 500),
            _timestamp(item.reviewed_at, "reviewed_at"),
            item.notes,
        )
        if item.notes is not None and (
            not isinstance(item.notes, str) or len(item.notes) > 4000
        ):
            raise ServiceEvidenceError("notes must be at most 4000 characters")
        with self._connect() as db:
            duplicate = db.execute(
                "SELECT * FROM legal_service_records WHERE service_id = ?",
                (item.service_id,),
            ).fetchone()
            if duplicate:
                if tuple(duplicate) != values:
                    raise ServiceEvidenceError("Conflicting duplicate service_id")
                return item
            db.execute(
                "INSERT INTO legal_service_records VALUES "
                "(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                values,
            )
        return item

    def add_event(self, item: ServiceEvent) -> ServiceEvent:
        if item.event_type not in self.EVENT_TYPES:
            raise ServiceEvidenceError("Unsupported event_type")
        metadata = json.dumps(item.metadata or {}, sort_keys=True)
        values = (
            _required(item.event_id, "event_id", 200),
            _required(item.service_id, "service_id", 200),
            item.event_type,
            _timestamp(item.occurred_at, "occurred_at"),
            _timestamp(item.recorded_at, "recorded_at"),
            _required(item.channel_reference, "channel_reference", 1000),
            _required(item.source_ref, "source_ref", 1000),
            _digest(item.source_sha256, "source_sha256"),
            _required(item.source_excerpt, "source_excerpt", 20000),
            _required(item.reviewed_by, "reviewed_by", 500),
            _timestamp(item.reviewed_at, "reviewed_at"),
            metadata,
        )
        with self._connect() as db:
            service = db.execute(
                "SELECT service_id FROM legal_service_records WHERE service_id = ?",
                (item.service_id,),
            ).fetchone()
            if service is None:
                raise ServiceEvidenceError("Unknown service record")
            duplicate = db.execute(
                "SELECT * FROM legal_service_events WHERE event_id = ?",
                (item.event_id,),
            ).fetchone()
            if duplicate:
                if tuple(duplicate) != values:
                    raise ServiceEvidenceError("Conflicting duplicate event_id")
                return item
            db.execute(
                "INSERT INTO legal_service_events VALUES "
                "(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                values,
            )
        return item

    def get_timeline(self, service_id: str) -> dict[str, Any] | None:
        with self._connect() as db:
            service = db.execute(
                "SELECT * FROM legal_service_records WHERE service_id = ?",
                (service_id,),
            ).fetchone()
            if service is None:
                return None
            events = db.execute(
                """SELECT * FROM legal_service_events WHERE service_id = ?
                ORDER BY occurred_at, event_id""",
                (service_id,),
            ).fetchall()
        return {
            "service": dict(service),
            "events": [
                {**dict(event), "metadata": json.loads(event["metadata"])}
                for event in events
            ],
            "delivery_effectiveness_legally_determined": False,
            "deadline_trigger_determined": False,
            "evidence_authenticity_verified": False,
            "manual_legal_review_required": True,
        }

    def list_for_proceeding(
        self, jurisdiction_id: str, proceeding_id: str
    ) -> list[dict[str, Any]]:
        with self._connect() as db:
            rows = db.execute(
                """SELECT * FROM legal_service_records
                WHERE jurisdiction_id = ? AND proceeding_id = ?
                ORDER BY service_id""",
                (jurisdiction_id, proceeding_id),
            ).fetchall()
        return [dict(row) for row in rows]

    def verify_event_source_digest(
        self, event_id: str, source_bytes: bytes
    ) -> bool:
        with self._connect() as db:
            row = db.execute(
                "SELECT source_sha256 FROM legal_service_events WHERE event_id = ?",
                (event_id,),
            ).fetchone()
        if row is None:
            raise LookupError("Unknown service event")
        return hashlib.sha256(source_bytes).hexdigest() == row["source_sha256"]

    def coverage_status(self) -> dict[str, int | bool]:
        with self._connect() as db:
            records = db.execute(
                "SELECT COUNT(*) FROM legal_service_records"
            ).fetchone()[0]
            events = db.execute(
                "SELECT COUNT(*) FROM legal_service_events"
            ).fetchone()[0]
        return {
            "service_records": records,
            "delivery_events": events,
            "records_present": records > 0,
            "events_present": events > 0,
            "delivery_effectiveness_verified": False,
            "deadline_triggers_verified": False,
            "coverage_complete": False,
        }
