"""Append-only lifecycle events for procedural deadline candidates.

Events record reviewed changes and their evidence. The projection is a
traceable administrative view, not an automatic legal determination.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any


class DeadlineEventError(ValueError):
    """Raised when a deadline lifecycle event is inconsistent."""


@dataclass(frozen=True)
class DeadlineLifecycleEvent:
    event_id: str
    calculation_id: str
    event_type: str
    occurred_at: datetime
    effective_date: date
    explanation: str
    source_ref: str
    source_sha256: str
    source_excerpt: str
    reviewed_by: str
    reviewed_at: datetime
    resulting_due_date: date | None = None
    related_event_id: str | None = None
    metadata: dict[str, Any] | None = None


def _required(value: str, field: str, limit: int = 4000) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise DeadlineEventError(f"{field} must contain 1..{limit} characters")
    return value.strip()


def _date(value: date, field: str) -> str:
    if not isinstance(value, date) or isinstance(value, datetime):
        raise DeadlineEventError(f"{field} must be a date")
    return value.isoformat()


def _timestamp(value: datetime, field: str) -> str:
    if not isinstance(value, datetime) or value.tzinfo is None:
        raise DeadlineEventError(f"{field} must be timezone-aware")
    if value.utcoffset() is None:
        raise DeadlineEventError(f"{field} must be timezone-aware")
    return value.astimezone(timezone.utc).isoformat()


def _sha(value: str) -> str:
    if not isinstance(value, str) or len(value) != 64:
        raise DeadlineEventError("source_sha256 must be a SHA-256 digest")
    try:
        int(value, 16)
    except ValueError as exc:
        raise DeadlineEventError("source_sha256 must be hexadecimal") from exc
    return value.lower()


class LegalDeadlineEventsAndExtensionEngine:
    """Stores deadline lifecycle events and derives a non-authoritative projection."""

    EVENT_TYPES = {
        "suspension", "resumption", "extension", "interruption",
        "correction", "completion", "cancellation", "review_note",
    }
    DATE_REQUIRED = {"extension", "correction"}
    RESUME_REQUIRES_SUSPENSION = True

    def __init__(
        self, calculation_engine: Any, database: str | Path = ":memory:"
    ) -> None:
        if calculation_engine is None:
            raise DeadlineEventError("A deadline calculation engine is required")
        self.calculation_engine = calculation_engine
        self.database = str(database)
        self._memory_connection = None
        if self.database == ":memory:":
            self._memory_connection = sqlite3.connect(":memory:")
            self._memory_connection.row_factory = sqlite3.Row
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        if self._memory_connection is not None:
            return self._memory_connection
        db = sqlite3.connect(self.database)
        db.row_factory = sqlite3.Row
        return db

    def _initialize(self) -> None:
        with self._connect() as db:
            db.executescript(
                """
                CREATE TABLE IF NOT EXISTS legal_deadline_lifecycle_events (
                    event_id TEXT PRIMARY KEY,
                    calculation_id TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    occurred_at TEXT NOT NULL,
                    effective_date TEXT NOT NULL,
                    explanation TEXT NOT NULL,
                    source_ref TEXT NOT NULL,
                    source_sha256 TEXT NOT NULL,
                    source_excerpt TEXT NOT NULL,
                    reviewed_by TEXT NOT NULL,
                    reviewed_at TEXT NOT NULL,
                    resulting_due_date TEXT,
                    related_event_id TEXT,
                    metadata TEXT NOT NULL,
                    event_sha256 TEXT NOT NULL,
                    UNIQUE(calculation_id, event_id),
                    CHECK(event_type IN (
                        'suspension', 'resumption', 'extension', 'interruption',
                        'correction', 'completion', 'cancellation', 'review_note'
                    ))
                );
                CREATE INDEX IF NOT EXISTS idx_deadline_lifecycle_events
                    ON legal_deadline_lifecycle_events(calculation_id, occurred_at, event_id);
                CREATE TRIGGER IF NOT EXISTS trg_deadline_lifecycle_no_update
                BEFORE UPDATE ON legal_deadline_lifecycle_events
                BEGIN
                    SELECT RAISE(ABORT, 'deadline lifecycle events are append-only');
                END;
                CREATE TRIGGER IF NOT EXISTS trg_deadline_lifecycle_no_delete
                BEFORE DELETE ON legal_deadline_lifecycle_events
                BEGIN
                    SELECT RAISE(ABORT, 'deadline lifecycle events are append-only');
                END;
                """
            )

    def add_event(self, item: DeadlineLifecycleEvent) -> dict[str, Any]:
        event_id = _required(item.event_id, "event_id", 200)
        calculation_id = _required(item.calculation_id, "calculation_id", 200)
        if item.event_type not in self.EVENT_TYPES:
            raise DeadlineEventError("Unsupported deadline event type")
        occurred = _timestamp(item.occurred_at, "occurred_at")
        effective = _date(item.effective_date, "effective_date")
        reviewed = _timestamp(item.reviewed_at, "reviewed_at")
        explanation = _required(item.explanation, "explanation", 10000)
        source_ref = _required(item.source_ref, "source_ref", 1000)
        source_hash = _sha(item.source_sha256)
        excerpt = _required(item.source_excerpt, "source_excerpt", 20000)
        reviewer = _required(item.reviewed_by, "reviewed_by", 500)
        resulting_due = (
            _date(item.resulting_due_date, "resulting_due_date")
            if item.resulting_due_date else None
        )
        related = (
            _required(item.related_event_id, "related_event_id", 200)
            if item.related_event_id else None
        )
        if item.event_type in self.DATE_REQUIRED and resulting_due is None:
            raise DeadlineEventError(
                "Extension and correction events require resulting_due_date"
            )
        if item.event_type not in self.DATE_REQUIRED and resulting_due is not None:
            raise DeadlineEventError(
                "Only extension and correction events may set resulting_due_date"
            )
        if item.event_type == "resumption" and related is None:
            raise DeadlineEventError("Resumption must reference its suspension event")
        metadata = json.dumps(item.metadata or {}, sort_keys=True, ensure_ascii=False)
        calculation = self.calculation_engine.get_calculation(calculation_id)
        if calculation is None:
            raise DeadlineEventError("Unknown deadline calculation")
        if effective < calculation["trigger_date"]:
            raise DeadlineEventError("Lifecycle event predates the calculation trigger")
        if occurred[:10] != effective:
            raise DeadlineEventError(
                "occurred_at date and effective_date must match; store distinct dates "
                "in metadata when the legal effect date differs"
            )
        values_without_hash = (
            event_id, calculation_id, item.event_type, occurred, effective,
            explanation, source_ref, source_hash, excerpt, reviewer, reviewed,
            resulting_due, related, metadata,
        )
        canonical = json.dumps(values_without_hash, ensure_ascii=False)
        event_hash = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        values = (*values_without_hash, event_hash)
        with self._connect() as db:
            duplicate = db.execute(
                "SELECT * FROM legal_deadline_lifecycle_events WHERE event_id = ?",
                (event_id,),
            ).fetchone()
            if duplicate:
                if tuple(duplicate) != values:
                    raise DeadlineEventError("Conflicting duplicate event_id")
                return self._decode(duplicate)
            prior = db.execute(
                """SELECT occurred_at FROM legal_deadline_lifecycle_events
                WHERE calculation_id = ? ORDER BY occurred_at DESC, event_id DESC LIMIT 1""",
                (calculation_id,),
            ).fetchone()
            if prior and occurred < prior["occurred_at"]:
                raise DeadlineEventError(
                    "Events must be appended in chronological occurrence order"
                )
            if related:
                linked = db.execute(
                    """SELECT event_type, calculation_id FROM
                    legal_deadline_lifecycle_events WHERE event_id = ?""",
                    (related,),
                ).fetchone()
                if linked is None or linked["calculation_id"] != calculation_id:
                    raise DeadlineEventError("Related event is missing or belongs elsewhere")
                if item.event_type == "resumption":
                    if linked["event_type"] != "suspension":
                        raise DeadlineEventError(
                            "Resumption must link to a suspension event"
                        )
                    prior_resumption = db.execute(
                        """SELECT 1 FROM legal_deadline_lifecycle_events
                        WHERE event_type = 'resumption' AND related_event_id = ?""",
                        (related,),
                    ).fetchone()
                    if prior_resumption:
                        raise DeadlineEventError(
                            "Suspension event already has a resumption"
                        )
            db.execute(
                "INSERT INTO legal_deadline_lifecycle_events VALUES "
                "(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                values,
            )
        return {
            **dict(zip((
                "event_id", "calculation_id", "event_type", "occurred_at",
                "effective_date", "explanation", "source_ref", "source_sha256",
                "source_excerpt", "reviewed_by", "reviewed_at",
                "resulting_due_date", "related_event_id", "metadata", "event_sha256",
            ), values)),
            "legal_effect_verified": False,
        }

    @staticmethod
    def _decode(row: sqlite3.Row) -> dict[str, Any]:
        return {
            **dict(row),
            "metadata": json.loads(row["metadata"]),
            "legal_effect_verified": False,
        }

    def list_events(self, calculation_id: str) -> list[dict[str, Any]]:
        with self._connect() as db:
            rows = db.execute(
                """SELECT * FROM legal_deadline_lifecycle_events
                WHERE calculation_id = ? ORDER BY occurred_at, event_id""",
                (calculation_id,),
            ).fetchall()
        return [self._decode(row) for row in rows]

    def project(self, calculation_id: str) -> dict[str, Any]:
        calculation = self.calculation_engine.get_calculation(calculation_id)
        if calculation is None:
            raise DeadlineEventError("Unknown deadline calculation")
        events = self.list_events(calculation_id)
        due_date = calculation["final_due_date"]
        suspended = False
        completed = False
        cancelled = False
        findings: list[str] = []
        suspension_ids: list[str] = []
        for event in events:
            kind = event["event_type"]
            if kind == "suspension":
                if suspended:
                    findings.append(f"Nested suspension requires review: {event['event_id']}")
                suspended = True
                suspension_ids.append(event["event_id"])
            elif kind == "resumption":
                if not suspended:
                    findings.append(f"Resumption without active suspension: {event['event_id']}")
                else:
                    suspended = False
            elif kind in {"extension", "correction"}:
                due_date = event["resulting_due_date"]
            elif kind == "interruption":
                findings.append(
                    f"Interruption requires a separately reviewed recalculation: "
                    f"{event['event_id']}"
                )
            elif kind == "completion":
                if completed or cancelled:
                    findings.append(
                        f"Additional terminal event requires review: {event['event_id']}"
                    )
                completed = True
            elif kind == "cancellation":
                if completed or cancelled:
                    findings.append(
                        f"Additional terminal event requires review: {event['event_id']}"
                    )
                cancelled = True
            elif kind == "review_note":
                findings.append(f"Review note recorded: {event['event_id']}")
        if suspended:
            findings.append("Deadline has an open suspension event")
        if completed and cancelled:
            findings.append("Both completion and cancellation are recorded")
        return {
            "calculation_id": calculation_id,
            "original_candidate_due_date": calculation["final_due_date"],
            "projected_candidate_due_date": due_date,
            "event_count": len(events),
            "suspended_flag": suspended,
            "completed_flag": completed,
            "cancelled_flag": cancelled,
            "suspension_event_ids": suspension_ids,
            "findings": findings,
            "projection_is_legal_determination": False,
            "manual_legal_review_required": True,
        }

    def verify_event_hashes(self, calculation_id: str) -> dict[str, Any]:
        events = self.list_events(calculation_id)
        findings = []
        checked = 0
        for event in events:
            values = (
                event["event_id"], event["calculation_id"], event["event_type"],
                event["occurred_at"], event["effective_date"], event["explanation"],
                event["source_ref"], event["source_sha256"], event["source_excerpt"],
                event["reviewed_by"], event["reviewed_at"],
                event["resulting_due_date"], event["related_event_id"],
                json.dumps(event["metadata"], sort_keys=True, ensure_ascii=False),
            )
            canonical = json.dumps(values, ensure_ascii=False)
            actual = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
            if actual != event["event_sha256"]:
                findings.append({
                    "event_id": event["event_id"],
                    "code": "EVENT_HASH_MISMATCH",
                })
            else:
                checked += 1
        return {
            "event_count": len(events),
            "events_checked": checked,
            "finding_count": len(findings),
            "findings": findings,
            "event_hashes_verified": bool(events) and checked == len(events),
            "legal_effect_verified": False,
        }

    def coverage_status(self) -> dict[str, int | bool]:
        with self._connect() as db:
            count = db.execute(
                "SELECT COUNT(*) FROM legal_deadline_lifecycle_events"
            ).fetchone()[0]
        return {
            "event_records": count,
            "events_present": count > 0,
            "event_integrity_verified": False,
            "legal_effect_verified": False,
            "deadline_projection_legally_confirmed": False,
        }
