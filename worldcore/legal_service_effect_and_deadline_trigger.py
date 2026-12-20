"""Reviewed legal-effect assessments for service events and deadline triggers.

The engine links delivery evidence to a time-bounded legal rule. It stores a
reviewer's determination; it never infers legal effectiveness or calculates
the start of a procedural period by itself.
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any


class ServiceEffectError(ValueError):
    """Raised when a service-effect rule or assessment is invalid."""


@dataclass(frozen=True)
class ServiceEffectRule:
    rule_id: str
    jurisdiction_id: str
    delivery_channel: str
    proceeding_type: str
    qualifying_event_types: tuple[str, ...]
    act_id: str
    provision_id: str
    version_id: str
    valid_from: date
    valid_until: date | None
    source_ref: str
    source_sha256: str
    source_excerpt: str
    reviewed_by: str
    reviewed_at: datetime
    conditions: dict[str, Any] | None = None


@dataclass(frozen=True)
class ServiceEffectAssessment:
    assessment_id: str
    rule_id: str
    service_id: str
    event_id: str
    assessment_status: str
    effective_at: datetime | None
    deadline_trigger_at: datetime | None
    rationale: str
    exception_applied: str | None
    source_ref: str
    source_sha256: str
    source_excerpt: str
    reviewed_by: str
    reviewed_at: datetime


def _date(value: date | str, field: str) -> str:
    try:
        parsed = date.fromisoformat(value) if isinstance(value, str) else value
    except ValueError as exc:
        raise ServiceEffectError(f"Invalid {field}") from exc
    if not isinstance(parsed, date) or isinstance(parsed, datetime):
        raise ServiceEffectError(f"Invalid {field}")
    return parsed.isoformat()


def _utc(value: datetime, field: str) -> str:
    if not isinstance(value, datetime) or value.tzinfo is None:
        raise ServiceEffectError(f"{field} must be timezone-aware")
    if value.utcoffset() is None:
        raise ServiceEffectError(f"{field} must be timezone-aware")
    return value.astimezone(timezone.utc).isoformat()


def _required(value: str, field: str, limit: int = 4000) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ServiceEffectError(f"{field} must contain 1..{limit} characters")
    return value.strip()


def _digest(value: str, field: str) -> str:
    if not isinstance(value, str) or len(value) != 64:
        raise ServiceEffectError(f"{field} must be a SHA-256 digest")
    try:
        int(value, 16)
    except ValueError as exc:
        raise ServiceEffectError(f"{field} must be hexadecimal") from exc
    return value.lower()


def _evidence(ref: str, digest: str, excerpt: str,
              reviewer: str, reviewed_at: datetime) -> tuple[str, ...]:
    return (
        _required(ref, "source_ref", 1000),
        _digest(digest, "source_sha256"),
        _required(excerpt, "source_excerpt", 20000),
        _required(reviewer, "reviewed_by", 500),
        _utc(reviewed_at, "reviewed_at"),
    )


class LegalServiceEffectAndDeadlineTriggerEngine:
    """Append-only register of reviewed service-effect rules and assessments."""

    STATUSES = {"effective", "not_effective", "undetermined"}

    def __init__(
        self, service_evidence_engine: Any, database: str | Path = ":memory:"
    ) -> None:
        if service_evidence_engine is None:
            raise ServiceEffectError("A service evidence engine is required")
        self.service_evidence_engine = service_evidence_engine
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
                CREATE TABLE IF NOT EXISTS service_effect_rules (
                    rule_id TEXT PRIMARY KEY,
                    jurisdiction_id TEXT NOT NULL,
                    delivery_channel TEXT NOT NULL,
                    proceeding_type TEXT NOT NULL,
                    qualifying_event_types TEXT NOT NULL,
                    act_id TEXT NOT NULL,
                    provision_id TEXT NOT NULL,
                    version_id TEXT NOT NULL,
                    valid_from TEXT NOT NULL,
                    valid_until TEXT,
                    source_ref TEXT NOT NULL,
                    source_sha256 TEXT NOT NULL,
                    source_excerpt TEXT NOT NULL,
                    reviewed_by TEXT NOT NULL,
                    reviewed_at TEXT NOT NULL,
                    conditions TEXT NOT NULL,
                    CHECK(valid_until IS NULL OR valid_until > valid_from)
                );
                CREATE INDEX IF NOT EXISTS idx_service_effect_rules
                    ON service_effect_rules(jurisdiction_id, delivery_channel,
                    proceeding_type, valid_from, valid_until);
                CREATE TABLE IF NOT EXISTS service_effect_assessments (
                    assessment_id TEXT PRIMARY KEY,
                    rule_id TEXT NOT NULL REFERENCES service_effect_rules(rule_id),
                    service_id TEXT NOT NULL,
                    event_id TEXT NOT NULL,
                    assessment_status TEXT NOT NULL,
                    effective_at TEXT,
                    deadline_trigger_at TEXT,
                    rationale TEXT NOT NULL,
                    exception_applied TEXT,
                    source_ref TEXT NOT NULL,
                    source_sha256 TEXT NOT NULL,
                    source_excerpt TEXT NOT NULL,
                    reviewed_by TEXT NOT NULL,
                    reviewed_at TEXT NOT NULL,
                    UNIQUE(rule_id, service_id, event_id),
                    CHECK(assessment_status IN
                        ('effective', 'not_effective', 'undetermined')),
                    CHECK(assessment_status = 'effective' OR
                        (effective_at IS NULL AND deadline_trigger_at IS NULL))
                );
                CREATE INDEX IF NOT EXISTS idx_service_effect_assessments_event
                    ON service_effect_assessments(service_id, event_id);
                CREATE TRIGGER IF NOT EXISTS trg_service_effect_rules_no_update
                BEFORE UPDATE ON service_effect_rules
                BEGIN
                    SELECT RAISE(ABORT, 'service effect rules are append-only');
                END;
                CREATE TRIGGER IF NOT EXISTS trg_service_effect_rules_no_delete
                BEFORE DELETE ON service_effect_rules
                BEGIN
                    SELECT RAISE(ABORT, 'service effect rules are append-only');
                END;
                CREATE TRIGGER IF NOT EXISTS trg_service_effect_assessments_no_update
                BEFORE UPDATE ON service_effect_assessments
                BEGIN
                    SELECT RAISE(ABORT, 'service effect assessments are append-only');
                END;
                CREATE TRIGGER IF NOT EXISTS trg_service_effect_assessments_no_delete
                BEFORE DELETE ON service_effect_assessments
                BEGIN
                    SELECT RAISE(ABORT, 'service effect assessments are append-only');
                END;
                """
            )

    def add_rule(self, item: ServiceEffectRule) -> ServiceEffectRule:
        start = _date(item.valid_from, "valid_from")
        end = _date(item.valid_until, "valid_until") if item.valid_until else None
        required = (
            _required(item.rule_id, "rule_id", 200),
            _required(item.jurisdiction_id, "jurisdiction_id", 200),
            _required(item.delivery_channel, "delivery_channel", 100),
            _required(item.proceeding_type, "proceeding_type", 200),
            _required(item.act_id, "act_id", 300),
            _required(item.provision_id, "provision_id", 300),
            _required(item.version_id, "version_id", 300),
        )
        events = sorted({_required(value, "qualifying_event_type", 100)
                         for value in item.qualifying_event_types})
        if not events:
            raise ServiceEffectError("At least one qualifying event type is required")
        evidence = _evidence(
            item.source_ref, item.source_sha256, item.source_excerpt,
            item.reviewed_by, item.reviewed_at,
        )
        conditions = json.dumps(item.conditions or {}, sort_keys=True)
        values = (*required, json.dumps(events), *required[4:],
                  start, end, *evidence, conditions)
        # Rebuild in schema order: identity, events, legal refs, interval, evidence.
        values = (
            required[0], required[1], required[2], required[3],
            json.dumps(events), required[4], required[5], required[6],
            start, end, *evidence, conditions,
        )
        with self._connect() as db:
            duplicate = db.execute(
                "SELECT * FROM service_effect_rules WHERE rule_id = ?",
                (item.rule_id,),
            ).fetchone()
            if duplicate:
                if tuple(duplicate) != values:
                    raise ServiceEffectError("Conflicting duplicate rule_id")
                return item
            db.execute(
                "INSERT INTO service_effect_rules VALUES "
                "(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                values,
            )
        return item

    def add_assessment(self, item: ServiceEffectAssessment) -> ServiceEffectAssessment:
        if item.assessment_status not in self.STATUSES:
            raise ServiceEffectError("Unsupported assessment_status")
        rule_id = _required(item.rule_id, "rule_id", 200)
        service_id = _required(item.service_id, "service_id", 200)
        event_id = _required(item.event_id, "event_id", 200)
        effective = _utc(item.effective_at, "effective_at") if item.effective_at else None
        trigger = (
            _utc(item.deadline_trigger_at, "deadline_trigger_at")
            if item.deadline_trigger_at else None
        )
        if item.assessment_status == "effective" and effective is None:
            raise ServiceEffectError("Effective assessment requires effective_at")
        if item.assessment_status != "effective" and (effective or trigger):
            raise ServiceEffectError("Non-effective or undetermined assessment cannot set dates")
        if trigger and effective and trigger < effective:
            raise ServiceEffectError("Deadline trigger cannot precede effective service")
        rationale = _required(item.rationale, "rationale", 10000)
        exception = (
            _required(item.exception_applied, "exception_applied", 4000)
            if item.exception_applied else None
        )
        evidence = _evidence(
            item.source_ref, item.source_sha256, item.source_excerpt,
            item.reviewed_by, item.reviewed_at,
        )
        values = (
            _required(item.assessment_id, "assessment_id", 200), rule_id,
            service_id, event_id, item.assessment_status, effective, trigger,
            rationale, exception, *evidence,
        )
        timeline = self.service_evidence_engine.get_timeline(service_id)
        if timeline is None:
            raise ServiceEffectError("Unknown service evidence record")
        service = timeline["service"]
        event = next(
            (entry for entry in timeline["events"] if entry["event_id"] == event_id),
            None,
        )
        if event is None:
            raise ServiceEffectError("Unknown delivery event for service record")
        with self._connect() as db:
            rule = db.execute(
                "SELECT * FROM service_effect_rules WHERE rule_id = ?", (rule_id,)
            ).fetchone()
            if rule is None:
                raise ServiceEffectError("Unknown service-effect rule")
            if service["jurisdiction_id"] != rule["jurisdiction_id"]:
                raise ServiceEffectError("Service and rule jurisdictions do not match")
            if service["delivery_channel"] != rule["delivery_channel"]:
                raise ServiceEffectError("Service channel does not match rule")
            if event["event_type"] not in json.loads(rule["qualifying_event_types"]):
                raise ServiceEffectError("Delivery event is not a qualifying event")
            event_day = event["occurred_at"][:10]
            if event_day < rule["valid_from"] or (
                rule["valid_until"] and event_day >= rule["valid_until"]
            ):
                raise ServiceEffectError("Rule is not valid on delivery event date")
            if effective and effective[:10] < rule["valid_from"]:
                raise ServiceEffectError("Effective date precedes rule validity")
            duplicate = db.execute(
                "SELECT * FROM service_effect_assessments WHERE assessment_id = ?",
                (item.assessment_id,),
            ).fetchone()
            if duplicate:
                if tuple(duplicate) != values:
                    raise ServiceEffectError("Conflicting duplicate assessment_id")
                return item
            db.execute(
                "INSERT INTO service_effect_assessments VALUES "
                "(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", values,
            )
        return item

    def get_assessment(self, assessment_id: str) -> dict[str, Any] | None:
        with self._connect() as db:
            row = db.execute(
                "SELECT * FROM service_effect_assessments WHERE assessment_id = ?",
                (assessment_id,),
            ).fetchone()
        if row is None:
            return None
        return {
            **dict(row),
            "legal_effect_determined_by_engine": False,
            "deadline_trigger_calculated_by_engine": False,
            "reviewer_determination_recorded": True,
        }

    def list_for_event(self, service_id: str, event_id: str) -> list[dict[str, Any]]:
        with self._connect() as db:
            rows = db.execute(
                """SELECT * FROM service_effect_assessments
                WHERE service_id = ? AND event_id = ? ORDER BY reviewed_at""",
                (service_id, event_id),
            ).fetchall()
        return [dict(row) for row in rows]

    def find_rules(
        self, jurisdiction_id: str, delivery_channel: str,
        proceeding_type: str, on_date: date | str,
    ) -> list[dict[str, Any]]:
        day = _date(on_date, "on_date")
        with self._connect() as db:
            rows = db.execute(
                """SELECT * FROM service_effect_rules
                WHERE jurisdiction_id = ? AND delivery_channel = ?
                AND proceeding_type = ? AND valid_from <= ?
                AND (valid_until IS NULL OR ? < valid_until)
                ORDER BY rule_id""",
                (jurisdiction_id, delivery_channel, proceeding_type, day, day),
            ).fetchall()
        return [
            {
                **dict(row),
                "qualifying_event_types": json.loads(row["qualifying_event_types"]),
                "conditions": json.loads(row["conditions"]),
                "legal_effect_automatically_determined": False,
            }
            for row in rows
        ]

    def coverage_status(self) -> dict[str, int | bool]:
        with self._connect() as db:
            rules = db.execute("SELECT COUNT(*) FROM service_effect_rules").fetchone()[0]
            assessments = db.execute(
                "SELECT COUNT(*) FROM service_effect_assessments"
            ).fetchone()[0]
        return {
            "rule_records": rules,
            "assessment_records": assessments,
            "rules_present": rules > 0,
            "assessments_present": assessments > 0,
            "legal_effect_verified": False,
            "deadline_trigger_verified": False,
            "jurisdictional_coverage_complete": False,
        }
