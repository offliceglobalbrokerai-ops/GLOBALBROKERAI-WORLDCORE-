"""Deterministic, evidence-linked procedural deadline calculation candidates.

This engine calculates only where the registered rule supplies a supported
period and counting convention. It records a candidate, not a legal opinion.
"""

from __future__ import annotations

import calendar
import hashlib
import json
import sqlite3
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any


class ProceduralDeadlineCalculationError(ValueError):
    """Raised when a deadline calculation request is inconsistent."""


@dataclass(frozen=True)
class DeadlineCalculationRequest:
    calculation_id: str
    service_effect_assessment_id: str
    remedy_rule_id: str
    jurisdiction_id: str
    proceeding_type: str
    remedy_type: str
    counting_convention: str
    start_day_included: bool
    calendar_id: str | None
    reviewed_by: str
    reviewed_at: datetime
    source_ref: str
    source_sha256: str
    source_excerpt: str
    exception_instruction: str | None = None


def _required(value: str, field: str, limit: int = 2000) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ProceduralDeadlineCalculationError(
            f"{field} must contain 1..{limit} characters"
        )
    return value.strip()


def _day(value: str, field: str) -> date:
    try:
        parsed = date.fromisoformat(value)
    except (TypeError, ValueError) as exc:
        raise ProceduralDeadlineCalculationError(f"Invalid {field}") from exc
    if parsed.isoformat() != value:
        raise ProceduralDeadlineCalculationError(f"{field} must use YYYY-MM-DD")
    return parsed


def _utc(value: datetime) -> str:
    if not isinstance(value, datetime) or value.tzinfo is None:
        raise ProceduralDeadlineCalculationError("reviewed_at must be timezone-aware")
    if value.utcoffset() is None:
        raise ProceduralDeadlineCalculationError("reviewed_at must be timezone-aware")
    return value.astimezone(timezone.utc).isoformat()


def _sha(value: str, field: str) -> str:
    if not isinstance(value, str) or len(value) != 64:
        raise ProceduralDeadlineCalculationError(f"{field} must be SHA-256")
    try:
        int(value, 16)
    except ValueError as exc:
        raise ProceduralDeadlineCalculationError(f"{field} must be hexadecimal") from exc
    return value.lower()


def _add_months(day: date, months: int) -> date:
    month_index = day.year * 12 + day.month - 1 + months
    year, month_zero = divmod(month_index, 12)
    month = month_zero + 1
    return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


def _add_years(day: date, years: int) -> date:
    target_year = day.year + years
    return date(
        target_year, day.month,
        min(day.day, calendar.monthrange(target_year, day.month)[1]),
    )


class LegalProceduralDeadlineCalculationEngine:
    """Calculates auditable deadline candidates from reviewed upstream records."""

    COUNTING_CONVENTIONS = {"calendar", "business"}
    ADJUSTMENT_RULES = {"extend_to_next_working_day", "no_extension"}
    SUPPORTED_UNITS = {"calendar_days", "business_days", "weeks", "months", "years"}

    def __init__(
        self,
        service_effect_engine: Any,
        service_evidence_engine: Any,
        remedy_limits_engine: Any,
        database: str | Path = ":memory:",
    ) -> None:
        if any(item is None for item in (
            service_effect_engine, service_evidence_engine, remedy_limits_engine
        )):
            raise ProceduralDeadlineCalculationError(
                "Service-effect, delivery-evidence and remedy-limit engines are required"
            )
        self.service_effect_engine = service_effect_engine
        self.service_evidence_engine = service_evidence_engine
        self.remedy_limits_engine = remedy_limits_engine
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
                CREATE TABLE IF NOT EXISTS procedural_deadline_calculations (
                    calculation_id TEXT PRIMARY KEY,
                    service_effect_assessment_id TEXT NOT NULL,
                    remedy_rule_id TEXT NOT NULL,
                    jurisdiction_id TEXT NOT NULL,
                    proceeding_type TEXT NOT NULL,
                    remedy_type TEXT NOT NULL,
                    trigger_at TEXT NOT NULL,
                    trigger_date TEXT NOT NULL,
                    period_value INTEGER NOT NULL,
                    period_unit TEXT NOT NULL,
                    counting_convention TEXT NOT NULL,
                    start_day_included INTEGER NOT NULL,
                    calendar_id TEXT,
                    base_due_date TEXT,
                    final_due_date TEXT,
                    adjustment_rule TEXT NOT NULL,
                    calculation_steps TEXT NOT NULL,
                    calculation_status TEXT NOT NULL,
                    exception_instruction TEXT,
                    reviewed_by TEXT NOT NULL,
                    reviewed_at TEXT NOT NULL,
                    source_ref TEXT NOT NULL,
                    source_sha256 TEXT NOT NULL,
                    source_excerpt TEXT NOT NULL,
                    calculation_sha256 TEXT NOT NULL,
                    UNIQUE(service_effect_assessment_id, remedy_rule_id)
                );
                CREATE INDEX IF NOT EXISTS idx_deadline_calculations_due
                    ON procedural_deadline_calculations(jurisdiction_id, final_due_date);
                CREATE TRIGGER IF NOT EXISTS trg_deadline_calculations_no_update
                BEFORE UPDATE ON procedural_deadline_calculations
                BEGIN
                    SELECT RAISE(ABORT, 'deadline calculations are append-only');
                END;
                CREATE TRIGGER IF NOT EXISTS trg_deadline_calculations_no_delete
                BEFORE DELETE ON procedural_deadline_calculations
                BEGIN
                    SELECT RAISE(ABORT, 'deadline calculations are append-only');
                END;
                """
            )

    @staticmethod
    def _next_working_day(day: date, non_working: set[date]) -> date:
        candidate = day
        while candidate.weekday() >= 5 or candidate in non_working:
            candidate += timedelta(days=1)
        return candidate

    @staticmethod
    def _is_working_day(day: date, non_working: set[date]) -> bool:
        return day.weekday() < 5 and day not in non_working

    def _load_calendar(
        self, calendar_id: str | None, jurisdiction_id: str, due_year: int
    ) -> tuple[set[date], dict[str, Any] | None]:
        if not calendar_id:
            return set(), None
        calendars = self.remedy_limits_engine
        # The existing public API exposes calendars through its SQLite registry.
        with calendars._connect() as db:
            row = db.execute(
                "SELECT * FROM procedural_calendars WHERE calendar_id = ?",
                (calendar_id,),
            ).fetchone()
        if row is None or row["jurisdiction_id"] != jurisdiction_id:
            raise ProceduralDeadlineCalculationError(
                "Calendar missing or jurisdiction mismatch"
            )
        dates = {_day(item, "calendar date") for item in json.loads(row["non_working_dates"])}
        if int(row["year"]) != due_year:
            raise ProceduralDeadlineCalculationError(
                "Calendar year does not match calculated deadline year"
            )
        return dates, dict(row)

    def calculate(self, request: DeadlineCalculationRequest) -> dict[str, Any]:
        calculation_id = _required(request.calculation_id, "calculation_id", 200)
        assessment_id = _required(
            request.service_effect_assessment_id, "service_effect_assessment_id", 200
        )
        rule_id = _required(request.remedy_rule_id, "remedy_rule_id", 200)
        jurisdiction = _required(request.jurisdiction_id, "jurisdiction_id", 100)
        proceeding = _required(request.proceeding_type, "proceeding_type", 200)
        remedy = _required(request.remedy_type, "remedy_type", 200)
        reviewer = _required(request.reviewed_by, "reviewed_by", 500)
        reviewed_at = _utc(request.reviewed_at)
        source_ref = _required(request.source_ref, "source_ref", 1000)
        source_hash = _sha(request.source_sha256, "source_sha256")
        source_excerpt = _required(request.source_excerpt, "source_excerpt", 20000)
        if request.counting_convention not in self.COUNTING_CONVENTIONS:
            raise ProceduralDeadlineCalculationError("Unsupported counting convention")

        assessment = self.service_effect_engine.get_assessment(assessment_id)
        if assessment is None:
            raise ProceduralDeadlineCalculationError("Unknown service-effect assessment")
        if assessment["assessment_status"] != "effective":
            raise ProceduralDeadlineCalculationError(
                "A confirmed effective-service assessment is required"
            )
        if not assessment["deadline_trigger_at"]:
            raise ProceduralDeadlineCalculationError(
                "Reviewed deadline trigger timestamp is missing"
            )
        service_id, event_id = assessment["service_id"], assessment["event_id"]
        timeline = self.service_evidence_engine.get_timeline(service_id)
        if timeline is None:
            raise ProceduralDeadlineCalculationError("Delivery evidence record is missing")
        event = next(
            (entry for entry in timeline["events"] if entry["event_id"] == event_id),
            None,
        )
        if event is None:
            raise ProceduralDeadlineCalculationError("Delivery evidence event is missing")
        if timeline["service"]["jurisdiction_id"] != jurisdiction:
            raise ProceduralDeadlineCalculationError("Jurisdiction mismatch")
        trigger_at = datetime.fromisoformat(assessment["deadline_trigger_at"])
        trigger_date = trigger_at.date()
        rules = self.remedy_limits_engine.find_rules(
            jurisdiction, remedy, proceeding, trigger_date
        )
        rule = next((item for item in rules if item["rule_id"] == rule_id), None)
        if rule is None:
            raise ProceduralDeadlineCalculationError(
                "No matching time-limit rule is valid on trigger date"
            )
        if rule["period_unit"] not in self.SUPPORTED_UNITS:
            raise ProceduralDeadlineCalculationError("Unsupported period unit")
        if rule["non_working_day_rule"] not in self.ADJUSTMENT_RULES:
            raise ProceduralDeadlineCalculationError(
                "Special or unknown non-working-day rule requires manual calculation"
            )
        if rule["period_unit"] == "business_days" and request.counting_convention != "business":
            raise ProceduralDeadlineCalculationError(
                "Business-day period requires business counting convention"
            )
        if rule["period_unit"] != "business_days" and request.counting_convention != "calendar":
            raise ProceduralDeadlineCalculationError(
                "This period unit requires calendar counting convention"
            )
        if rule["period_unit"] in {"business_days", "months", "years", "weeks"}:
            if request.calendar_id is None and rule["period_unit"] == "business_days":
                raise ProceduralDeadlineCalculationError(
                    "Business-day calculation requires a reviewed calendar"
                )

        non_working, calendar_row = self._load_calendar(
            request.calendar_id, jurisdiction, trigger_date.year
        ) if request.calendar_id else (set(), None)
        first_counted = trigger_date if request.start_day_included else (
            trigger_date + timedelta(days=1)
        )
        steps = [
            f"Trigger timestamp: {trigger_at.isoformat()}",
            f"Trigger date: {trigger_date.isoformat()}",
            f"Counting convention: {request.counting_convention}",
            f"Start day included: {request.start_day_included}",
            f"Period: {rule['period_value']} {rule['period_unit']}",
        ]
        if rule["period_unit"] in {"calendar_days", "business_days"}:
            cursor = first_counted
            remaining = int(rule["period_value"])
            while remaining:
                if rule["period_unit"] == "calendar_days":
                    remaining -= 1
                elif self._is_working_day(cursor, non_working):
                    remaining -= 1
                if remaining:
                    cursor += timedelta(days=1)
            base_due = cursor
        elif rule["period_unit"] == "weeks":
            base_due = (
                first_counted + timedelta(weeks=int(rule["period_value"]))
                - timedelta(days=1)
            )
        elif rule["period_unit"] == "months":
            base_due = _add_months(first_counted, int(rule["period_value"])) - timedelta(days=1)
        else:
            base_due = _add_years(first_counted, int(rule["period_value"])) - timedelta(days=1)
        steps.append(f"Base due date: {base_due.isoformat()}")
        if calendar_row and base_due.year != trigger_date.year:
            raise ProceduralDeadlineCalculationError(
                "A single-year calendar cannot verify a deadline crossing calendar years"
            )

        adjustment = rule["non_working_day_rule"]
        final_due = base_due
        if adjustment == "extend_to_next_working_day":
            if request.calendar_id is None:
                raise ProceduralDeadlineCalculationError(
                    "Next-working-day adjustment requires a reviewed calendar"
                )
            final_due = self._next_working_day(base_due, non_working)
            steps.append(f"Adjusted to next working day: {final_due.isoformat()}")
        else:
            steps.append("No non-working-day extension applied by registered rule")
        if calendar_row and final_due.year != trigger_date.year:
            raise ProceduralDeadlineCalculationError(
                "A single-year calendar cannot verify the adjusted deadline year"
            )
        if calendar_row:
            steps.append(
                f"Calendar: {calendar_row['calendar_id']} / "
                f"{calendar_row['source_ref']} / SHA-256 {calendar_row['source_sha256']}"
            )
        steps.append(
            "Candidate only: legal interpretation, applicability and completeness "
            "remain unverified."
        )
        status = "candidate_calculated"
        if request.exception_instruction:
            steps.append(
                "Exception instruction supplied; it was not automatically applied: "
                + _required(request.exception_instruction, "exception_instruction", 4000)
            )
            status = "manual_review_required"
        payload = {
            "calculation_id": calculation_id,
            "service_effect_assessment_id": assessment_id,
            "remedy_rule_id": rule_id,
            "jurisdiction_id": jurisdiction,
            "proceeding_type": proceeding,
            "remedy_type": remedy,
            "trigger_at": trigger_at.isoformat(),
            "trigger_date": trigger_date.isoformat(),
            "period_value": int(rule["period_value"]),
            "period_unit": rule["period_unit"],
            "counting_convention": request.counting_convention,
            "start_day_included": int(request.start_day_included),
            "calendar_id": request.calendar_id,
            "base_due_date": base_due.isoformat(),
            "final_due_date": final_due.isoformat(),
            "adjustment_rule": adjustment,
            "calculation_steps": json.dumps(steps, ensure_ascii=False),
            "calculation_status": status,
            "exception_instruction": request.exception_instruction,
            "reviewed_by": reviewer,
            "reviewed_at": reviewed_at,
            "source_ref": source_ref,
            "source_sha256": source_hash,
            "source_excerpt": source_excerpt,
        }
        canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False)
        payload["calculation_sha256"] = hashlib.sha256(
            canonical.encode("utf-8")
        ).hexdigest()
        columns = tuple(payload)
        values = tuple(payload[key] for key in columns)
        with self._connect() as db:
            duplicate = db.execute(
                "SELECT * FROM procedural_deadline_calculations WHERE calculation_id = ?",
                (calculation_id,),
            ).fetchone()
            if duplicate:
                if tuple(duplicate) != values:
                    raise ProceduralDeadlineCalculationError(
                        "Conflicting duplicate calculation_id"
                    )
                return self._decode(duplicate)
            db.execute(
                f"INSERT INTO procedural_deadline_calculations "
                f"({', '.join(columns)}) VALUES ({', '.join('?' for _ in columns)})",
                values,
            )
        return {
            **payload,
            "legal_applicability_verified": False,
            "deadline_legally_confirmed": False,
            "manual_legal_review_required": True,
        }

    @staticmethod
    def _decode(row: sqlite3.Row) -> dict[str, Any]:
        return {
            **dict(row),
            "calculation_steps": json.loads(row["calculation_steps"]),
            "legal_applicability_verified": False,
            "deadline_legally_confirmed": False,
            "manual_legal_review_required": True,
        }

    def get_calculation(self, calculation_id: str) -> dict[str, Any] | None:
        with self._connect() as db:
            row = db.execute(
                "SELECT * FROM procedural_deadline_calculations WHERE calculation_id = ?",
                (calculation_id,),
            ).fetchone()
        return self._decode(row) if row else None

    def list_by_due_date(
        self, jurisdiction_id: str, start_date: str, end_date: str
    ) -> list[dict[str, Any]]:
        start, end = _day(start_date, "start_date"), _day(end_date, "end_date")
        if end < start:
            raise ProceduralDeadlineCalculationError("end_date precedes start_date")
        with self._connect() as db:
            rows = db.execute(
                """SELECT * FROM procedural_deadline_calculations
                WHERE jurisdiction_id = ? AND final_due_date BETWEEN ? AND ?
                ORDER BY final_due_date, calculation_id""",
                (jurisdiction_id, start.isoformat(), end.isoformat()),
            ).fetchall()
        return [self._decode(row) for row in rows]

    def coverage_status(self) -> dict[str, int | bool]:
        with self._connect() as db:
            count = db.execute(
                "SELECT COUNT(*) FROM procedural_deadline_calculations"
            ).fetchone()[0]
        return {
            "calculation_records": count,
            "calculations_present": count > 0,
            "legal_applicability_verified": False,
            "deadline_legally_confirmed": False,
            "historical_coverage_complete": False,
        }
