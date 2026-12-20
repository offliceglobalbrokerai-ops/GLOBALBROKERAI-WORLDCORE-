"""Evidence-backed register of procedural remedy time-limit rules.

The engine stores legal rule metadata and reviewed calculations supplied by a
caller. It does not infer a deadline or decide admissibility.
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any


class RemedyLimitError(ValueError):
    """Raised when a procedural time-limit record is invalid."""


@dataclass(frozen=True)
class RemedyLimitRule:
    rule_id: str
    jurisdiction_id: str
    proceeding_type: str
    remedy_type: str
    triggering_event: str
    period_value: int
    period_unit: str
    computation_method: str
    service_rule: str
    non_working_day_rule: str
    valid_from: date
    valid_until: date | None
    act_id: str
    provision_id: str
    version_id: str
    source_ref: str
    source_sha256: str
    source_excerpt: str
    reviewed_by: str
    reviewed_at: datetime
    exception_metadata: dict[str, Any] | None = None


@dataclass(frozen=True)
class RemedyLimitAssessment:
    assessment_id: str
    rule_id: str
    triggering_event_date: date
    service_date: date | None
    calculated_due_date: date
    calculation_method: str
    calculation_steps: str
    calendar_id: str | None
    reviewer: str
    reviewed_at: datetime
    source_ref: str
    source_sha256: str
    source_excerpt: str


@dataclass(frozen=True)
class ProceduralCalendar:
    calendar_id: str
    jurisdiction_id: str
    calendar_name: str
    year: int
    non_working_dates: tuple[date, ...]
    source_ref: str
    source_sha256: str
    reviewed_by: str
    reviewed_at: datetime


def _day(value: date | str, field: str) -> str:
    try:
        parsed = date.fromisoformat(value) if isinstance(value, str) else value
    except ValueError as exc:
        raise RemedyLimitError(f"Invalid {field}") from exc
    if not isinstance(parsed, date) or isinstance(parsed, datetime):
        raise RemedyLimitError(f"Invalid {field}")
    return parsed.isoformat()


def _utc(value: datetime) -> str:
    if value.tzinfo is None or value.utcoffset() is None:
        raise RemedyLimitError("reviewed_at must be timezone-aware")
    return value.astimezone(timezone.utc).isoformat()


def _evidence(ref: str, digest: str, excerpt: str,
              reviewer: str, reviewed_at: datetime) -> None:
    if not all(item.strip() for item in (ref, excerpt, reviewer)):
        raise RemedyLimitError("Source, excerpt and reviewer are required")
    if len(digest) != 64:
        raise RemedyLimitError("source_sha256 must be a SHA-256 digest")
    try:
        int(digest, 16)
    except ValueError as exc:
        raise RemedyLimitError("source_sha256 must be hexadecimal") from exc
    _utc(reviewed_at)


class LegalProceduralRemedyLimitsEngine:
    """Stores versioned remedy rules, calendars, and reviewed assessments."""

    PERIOD_UNITS = {"calendar_days", "business_days", "weeks", "months", "years"}
    COMPUTATION_METHODS = {
        "statutory_rule", "court_order", "reviewed_manual", "other",
    }
    SERVICE_RULES = {
        "publication", "personal_service", "data_box", "postal_service",
        "announcement", "event_date", "other",
    }
    NON_WORKING_RULES = {
        "extend_to_next_working_day", "no_extension", "special_rule", "unknown",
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
                CREATE TABLE IF NOT EXISTS remedy_limit_rules (
                    rule_id TEXT PRIMARY KEY,
                    jurisdiction_id TEXT NOT NULL,
                    proceeding_type TEXT NOT NULL,
                    remedy_type TEXT NOT NULL,
                    triggering_event TEXT NOT NULL,
                    period_value INTEGER NOT NULL CHECK(period_value > 0),
                    period_unit TEXT NOT NULL,
                    computation_method TEXT NOT NULL,
                    service_rule TEXT NOT NULL,
                    non_working_day_rule TEXT NOT NULL,
                    valid_from TEXT NOT NULL,
                    valid_until TEXT,
                    act_id TEXT NOT NULL,
                    provision_id TEXT NOT NULL,
                    version_id TEXT NOT NULL,
                    source_ref TEXT NOT NULL,
                    source_sha256 TEXT NOT NULL,
                    source_excerpt TEXT NOT NULL,
                    reviewed_by TEXT NOT NULL,
                    reviewed_at TEXT NOT NULL,
                    exception_metadata TEXT NOT NULL,
                    CHECK(valid_until IS NULL OR valid_until > valid_from)
                );
                CREATE INDEX IF NOT EXISTS idx_remedy_limit_rules
                    ON remedy_limit_rules(jurisdiction_id, remedy_type,
                    proceeding_type, valid_from, valid_until);
                CREATE TABLE IF NOT EXISTS procedural_calendars (
                    calendar_id TEXT PRIMARY KEY,
                    jurisdiction_id TEXT NOT NULL,
                    calendar_name TEXT NOT NULL,
                    year INTEGER NOT NULL,
                    non_working_dates TEXT NOT NULL,
                    source_ref TEXT NOT NULL,
                    source_sha256 TEXT NOT NULL,
                    reviewed_by TEXT NOT NULL,
                    reviewed_at TEXT NOT NULL,
                    UNIQUE(jurisdiction_id, calendar_name, year)
                );
                CREATE TABLE IF NOT EXISTS remedy_limit_assessments (
                    assessment_id TEXT PRIMARY KEY,
                    rule_id TEXT NOT NULL REFERENCES remedy_limit_rules(rule_id),
                    triggering_event_date TEXT NOT NULL,
                    service_date TEXT,
                    calculated_due_date TEXT NOT NULL,
                    calculation_method TEXT NOT NULL,
                    calculation_steps TEXT NOT NULL,
                    calendar_id TEXT REFERENCES procedural_calendars(calendar_id),
                    reviewer TEXT NOT NULL,
                    reviewed_at TEXT NOT NULL,
                    source_ref TEXT NOT NULL,
                    source_sha256 TEXT NOT NULL,
                    source_excerpt TEXT NOT NULL
                );
                """
            )

    def add_rule(self, rule: RemedyLimitRule) -> RemedyLimitRule:
        start = _day(rule.valid_from, "valid_from")
        end = _day(rule.valid_until, "valid_until") if rule.valid_until else None
        if rule.period_value < 1 or rule.period_unit not in self.PERIOD_UNITS:
            raise RemedyLimitError("Invalid period value or unit")
        if rule.computation_method not in self.COMPUTATION_METHODS:
            raise RemedyLimitError("Unsupported computation_method")
        if rule.service_rule not in self.SERVICE_RULES:
            raise RemedyLimitError("Unsupported service_rule")
        if rule.non_working_day_rule not in self.NON_WORKING_RULES:
            raise RemedyLimitError("Unsupported non_working_day_rule")
        required = (
            rule.rule_id, rule.jurisdiction_id, rule.proceeding_type,
            rule.remedy_type, rule.triggering_event, rule.act_id,
            rule.provision_id, rule.version_id,
        )
        if any(not item.strip() for item in required):
            raise RemedyLimitError("Rule identity and legal reference are required")
        _evidence(rule.source_ref, rule.source_sha256, rule.source_excerpt,
                  rule.reviewed_by, rule.reviewed_at)
        exceptions = json.dumps(rule.exception_metadata or {}, sort_keys=True)
        values = (
            rule.rule_id, rule.jurisdiction_id, rule.proceeding_type,
            rule.remedy_type, rule.triggering_event, rule.period_value,
            rule.period_unit, rule.computation_method, rule.service_rule,
            rule.non_working_day_rule, start, end, rule.act_id,
            rule.provision_id, rule.version_id, rule.source_ref,
            rule.source_sha256, rule.source_excerpt, rule.reviewed_by,
            _utc(rule.reviewed_at), exceptions,
        )
        with self._connect() as db:
            duplicate = db.execute(
                "SELECT * FROM remedy_limit_rules WHERE rule_id = ?",
                (rule.rule_id,),
            ).fetchone()
            if duplicate:
                if tuple(duplicate) != values:
                    raise RemedyLimitError("Conflicting duplicate rule_id")
                return rule
            db.execute("INSERT INTO remedy_limit_rules VALUES "
                       "(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                       values)
        return rule

    def add_calendar(self, calendar: ProceduralCalendar) -> ProceduralCalendar:
        if calendar.year < 1 or not calendar.calendar_id.strip():
            raise RemedyLimitError("Invalid calendar identity or year")
        _evidence(calendar.source_ref, calendar.source_sha256,
                  calendar.calendar_name, calendar.reviewed_by, calendar.reviewed_at)
        dates = sorted({_day(item, "non_working_date")
                        for item in calendar.non_working_dates})
        if any(not item.startswith(f"{calendar.year:04d}-") for item in dates):
            raise RemedyLimitError("Calendar dates must belong to calendar year")
        encoded = json.dumps(dates)
        values = (
            calendar.calendar_id, calendar.jurisdiction_id, calendar.calendar_name,
            calendar.year, encoded, calendar.source_ref, calendar.source_sha256,
            calendar.reviewed_by, _utc(calendar.reviewed_at),
        )
        with self._connect() as db:
            duplicate = db.execute(
                "SELECT * FROM procedural_calendars WHERE calendar_id = ?",
                (calendar.calendar_id,),
            ).fetchone()
            if duplicate:
                if tuple(duplicate) != values:
                    raise RemedyLimitError("Conflicting duplicate calendar_id")
                return calendar
            db.execute("INSERT INTO procedural_calendars VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                       values)
        return calendar

    def add_assessment(self, item: RemedyLimitAssessment) -> RemedyLimitAssessment:
        trigger = _day(item.triggering_event_date, "triggering_event_date")
        service = _day(item.service_date, "service_date") if item.service_date else None
        due = _day(item.calculated_due_date, "calculated_due_date")
        if not item.assessment_id.strip() or not item.rule_id.strip():
            raise RemedyLimitError("Assessment and rule IDs are required")
        if not item.calculation_method.strip() or not item.calculation_steps.strip():
            raise RemedyLimitError("Calculation method and steps are required")
        _evidence(item.source_ref, item.source_sha256, item.source_excerpt,
                  item.reviewer, item.reviewed_at)
        values = (
            item.assessment_id, item.rule_id, trigger, service, due,
            item.calculation_method, item.calculation_steps, item.calendar_id,
            item.reviewer, _utc(item.reviewed_at), item.source_ref,
            item.source_sha256, item.source_excerpt,
        )
        with self._connect() as db:
            rule = db.execute(
                "SELECT jurisdiction_id FROM remedy_limit_rules WHERE rule_id = ?",
                (item.rule_id,),
            ).fetchone()
            if rule is None:
                raise RemedyLimitError("Unknown remedy limit rule")
            if item.calendar_id:
                calendar = db.execute(
                    "SELECT jurisdiction_id FROM procedural_calendars "
                    "WHERE calendar_id = ?", (item.calendar_id,),
                ).fetchone()
                if calendar is None or calendar["jurisdiction_id"] != rule["jurisdiction_id"]:
                    raise RemedyLimitError("Calendar missing or jurisdiction mismatch")
            duplicate = db.execute(
                "SELECT * FROM remedy_limit_assessments WHERE assessment_id = ?",
                (item.assessment_id,),
            ).fetchone()
            if duplicate:
                if tuple(duplicate) != values:
                    raise RemedyLimitError("Conflicting duplicate assessment_id")
                return item
            db.execute(
                "INSERT INTO remedy_limit_assessments VALUES "
                "(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", values
            )
        return item

    def find_rules(
        self, jurisdiction_id: str, remedy_type: str,
        proceeding_type: str, on_date: date | str,
    ) -> list[dict[str, Any]]:
        day = _day(on_date, "on_date")
        with self._connect() as db:
            rows = db.execute(
                """SELECT * FROM remedy_limit_rules
                WHERE jurisdiction_id = ? AND remedy_type = ?
                AND proceeding_type = ? AND valid_from <= ?
                AND (valid_until IS NULL OR ? < valid_until)
                ORDER BY rule_id""",
                (jurisdiction_id, remedy_type, proceeding_type, day, day),
            ).fetchall()
        results = []
        for row in rows:
            result = dict(row)
            result["exception_metadata"] = json.loads(result["exception_metadata"])
            result["deadline_calculation_automatic"] = False
            result["legal_applicability_verified"] = False
            results.append(result)
        return results

    def get_assessment(self, assessment_id: str) -> dict[str, Any] | None:
        with self._connect() as db:
            row = db.execute(
                "SELECT * FROM remedy_limit_assessments WHERE assessment_id = ?",
                (assessment_id,),
            ).fetchone()
        return dict(row) if row else None

    def coverage_status(self) -> dict[str, int | bool]:
        with self._connect() as db:
            rules = db.execute("SELECT COUNT(*) FROM remedy_limit_rules").fetchone()[0]
            calendars = db.execute(
                "SELECT COUNT(*) FROM procedural_calendars"
            ).fetchone()[0]
            assessments = db.execute(
                "SELECT COUNT(*) FROM remedy_limit_assessments"
            ).fetchone()[0]
        return {
            "rule_records": rules,
            "calendar_records": calendars,
            "assessment_records": assessments,
            "rules_present": rules > 0,
            "calendars_present": calendars > 0,
            "assessments_present": assessments > 0,
            "deadline_calculation_verified": False,
            "legal_applicability_verified": False,
            "historical_coverage_complete": False,
        }
