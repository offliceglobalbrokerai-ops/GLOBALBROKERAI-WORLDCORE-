"""Evidence-backed registry of procedural court routes and review paths.

The engine stores reviewed procedural route metadata. It does not determine
admissibility, calculate filing deadlines, or decide which remedy applies.
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any


class CourtRoutingError(ValueError):
    """Raised when procedural court route metadata is invalid."""


@dataclass(frozen=True)
class CourtRoute:
    route_id: str
    jurisdiction_id: str
    source_court_id: str
    target_court_id: str
    route_type: str
    proceeding_type: str
    procedural_stage: str
    remedy_type: str
    valid_from: date
    valid_until: date | None
    source_ref: str
    source_sha256: str
    source_excerpt: str
    reviewed_by: str
    reviewed_at: datetime
    conditions: dict[str, Any] | None = None


@dataclass(frozen=True)
class RouteStep:
    step_id: str
    route_id: str
    sequence_number: int
    action: str
    responsible_party: str
    required_document: str
    source_ref: str
    source_sha256: str
    source_excerpt: str
    reviewed_by: str
    reviewed_at: datetime


def _date(value: date | str, field: str) -> str:
    try:
        parsed = date.fromisoformat(value) if isinstance(value, str) else value
    except ValueError as exc:
        raise CourtRoutingError(f"Invalid {field}") from exc
    if not isinstance(parsed, date) or isinstance(parsed, datetime):
        raise CourtRoutingError(f"Invalid {field}")
    return parsed.isoformat()


def _utc(value: datetime) -> str:
    if value.tzinfo is None or value.utcoffset() is None:
        raise CourtRoutingError("reviewed_at must be timezone-aware")
    return value.astimezone(timezone.utc).isoformat()


def _evidence(ref: str, digest: str, excerpt: str,
              reviewer: str, reviewed_at: datetime) -> None:
    if not all(item.strip() for item in (ref, excerpt, reviewer)):
        raise CourtRoutingError("Evidence reference, excerpt and reviewer are required")
    if len(digest) != 64:
        raise CourtRoutingError("source_sha256 must contain 64 hexadecimal characters")
    try:
        int(digest, 16)
    except ValueError as exc:
        raise CourtRoutingError("source_sha256 must be hexadecimal") from exc
    _utc(reviewed_at)


class LegalCourtDecisionRoutingEngine:
    """Stores temporal routes, their ordered steps, and review relationships."""

    ROUTE_TYPES = {
        "appeal", "cassation", "constitutional_complaint", "extraordinary_review",
        "remand", "jurisdiction_transfer", "administrative_review", "other",
    }
    REMEDY_TYPES = {
        "appeal", "cassation_complaint", "constitutional_complaint",
        "reopening", "supervisory_review", "none", "other",
    }

    def __init__(self, database: str | Path = ":memory:") -> None:
        self.database = str(database)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.database)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        return db

    def _initialize(self) -> None:
        with self._connect() as db:
            db.executescript(
                """
                CREATE TABLE IF NOT EXISTS court_routes (
                    route_id TEXT PRIMARY KEY,
                    jurisdiction_id TEXT NOT NULL,
                    source_court_id TEXT NOT NULL,
                    target_court_id TEXT NOT NULL,
                    route_type TEXT NOT NULL,
                    proceeding_type TEXT NOT NULL,
                    procedural_stage TEXT NOT NULL,
                    remedy_type TEXT NOT NULL,
                    valid_from TEXT NOT NULL,
                    valid_until TEXT,
                    source_ref TEXT NOT NULL,
                    source_sha256 TEXT NOT NULL,
                    source_excerpt TEXT NOT NULL,
                    reviewed_by TEXT NOT NULL,
                    reviewed_at TEXT NOT NULL,
                    conditions TEXT NOT NULL,
                    CHECK(source_court_id != target_court_id),
                    CHECK(valid_until IS NULL OR valid_until > valid_from)
                );
                CREATE INDEX IF NOT EXISTS idx_court_routes_lookup
                    ON court_routes(jurisdiction_id, proceeding_type,
                    procedural_stage, valid_from, valid_until);
                CREATE TABLE IF NOT EXISTS court_route_steps (
                    step_id TEXT PRIMARY KEY,
                    route_id TEXT NOT NULL REFERENCES court_routes(route_id),
                    sequence_number INTEGER NOT NULL CHECK(sequence_number > 0),
                    action TEXT NOT NULL,
                    responsible_party TEXT NOT NULL,
                    required_document TEXT NOT NULL,
                    source_ref TEXT NOT NULL,
                    source_sha256 TEXT NOT NULL,
                    source_excerpt TEXT NOT NULL,
                    reviewed_by TEXT NOT NULL,
                    reviewed_at TEXT NOT NULL,
                    UNIQUE(route_id, sequence_number)
                );
                """
            )

    def add_route(self, route: CourtRoute) -> CourtRoute:
        start = _date(route.valid_from, "valid_from")
        end = _date(route.valid_until, "valid_until") if route.valid_until else None
        if route.route_type not in self.ROUTE_TYPES:
            raise CourtRoutingError("Unsupported route_type")
        if route.remedy_type not in self.REMEDY_TYPES:
            raise CourtRoutingError("Unsupported remedy_type")
        required = (
            route.route_id, route.jurisdiction_id, route.source_court_id,
            route.target_court_id, route.proceeding_type, route.procedural_stage,
        )
        if any(not item.strip() for item in required):
            raise CourtRoutingError("Route identity and classification are required")
        if route.source_court_id == route.target_court_id:
            raise CourtRoutingError("Source and target courts must differ")
        _evidence(route.source_ref, route.source_sha256, route.source_excerpt,
                  route.reviewed_by, route.reviewed_at)
        conditions = json.dumps(route.conditions or {}, sort_keys=True)
        values = (
            route.route_id, route.jurisdiction_id, route.source_court_id,
            route.target_court_id, route.route_type, route.proceeding_type,
            route.procedural_stage, route.remedy_type, start, end,
            route.source_ref, route.source_sha256, route.source_excerpt,
            route.reviewed_by, _utc(route.reviewed_at), conditions,
        )
        with self._connect() as db:
            duplicate = db.execute(
                "SELECT * FROM court_routes WHERE route_id = ?", (route.route_id,)
            ).fetchone()
            if duplicate:
                if tuple(duplicate) != values:
                    raise CourtRoutingError("Conflicting duplicate route_id")
                return route
            db.execute(
                "INSERT INTO court_routes VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, "
                "?, ?, ?, ?, ?, ?)", values
            )
        return route

    def add_step(self, step: RouteStep) -> RouteStep:
        if step.sequence_number < 1:
            raise CourtRoutingError("sequence_number must be positive")
        if not all(item.strip() for item in (
            step.step_id, step.route_id, step.action,
            step.responsible_party, step.required_document,
        )):
            raise CourtRoutingError("Route step fields are required")
        _evidence(step.source_ref, step.source_sha256, step.source_excerpt,
                  step.reviewed_by, step.reviewed_at)
        values = (
            step.step_id, step.route_id, step.sequence_number, step.action,
            step.responsible_party, step.required_document, step.source_ref,
            step.source_sha256, step.source_excerpt, step.reviewed_by,
            _utc(step.reviewed_at),
        )
        with self._connect() as db:
            route = db.execute(
                "SELECT route_id FROM court_routes WHERE route_id = ?",
                (step.route_id,),
            ).fetchone()
            if route is None:
                raise CourtRoutingError("Unknown route")
            duplicate = db.execute(
                "SELECT * FROM court_route_steps WHERE step_id = ?", (step.step_id,)
            ).fetchone()
            if duplicate:
                if tuple(duplicate) != values:
                    raise CourtRoutingError("Conflicting duplicate step_id")
                return step
            db.execute(
                "INSERT INTO court_route_steps VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                values,
            )
        return step

    def get_route(self, route_id: str, on_date: date | str) -> dict[str, Any] | None:
        day = _date(on_date, "on_date")
        with self._connect() as db:
            row = db.execute(
                """SELECT * FROM court_routes WHERE route_id = ?
                AND valid_from <= ? AND (valid_until IS NULL OR ? < valid_until)""",
                (route_id, day, day),
            ).fetchone()
            if row is None:
                return None
            result = dict(row)
            result["conditions"] = json.loads(result["conditions"])
            steps = db.execute(
                """SELECT * FROM court_route_steps WHERE route_id = ?
                ORDER BY sequence_number""",
                (route_id,),
            ).fetchall()
        result["steps"] = [dict(step) for step in steps]
        result["route_applicability_determined"] = False
        result["procedural_admissibility_verified"] = False
        return result

    def find_routes(
        self,
        jurisdiction_id: str,
        proceeding_type: str,
        procedural_stage: str,
        on_date: date | str,
    ) -> dict[str, Any]:
        day = _date(on_date, "on_date")
        with self._connect() as db:
            rows = db.execute(
                """SELECT * FROM court_routes
                WHERE jurisdiction_id = ? AND proceeding_type = ?
                AND procedural_stage = ? AND valid_from <= ?
                AND (valid_until IS NULL OR ? < valid_until)
                ORDER BY route_type, source_court_id, target_court_id""",
                (jurisdiction_id, proceeding_type, procedural_stage, day, day),
            ).fetchall()
        routes = []
        for row in rows:
            item = dict(row)
            item["conditions"] = json.loads(item["conditions"])
            routes.append(item)
        return {
            "jurisdiction_id": jurisdiction_id,
            "date": day,
            "routes": routes,
            "route_count": len(routes),
            "route_applicability_determined": False,
            "manual_legal_review_required": True,
            "coverage_exhaustive": False,
        }

    def coverage_status(self) -> dict[str, int | bool]:
        with self._connect() as db:
            routes = db.execute("SELECT COUNT(*) FROM court_routes").fetchone()[0]
            steps = db.execute(
                "SELECT COUNT(*) FROM court_route_steps"
            ).fetchone()[0]
        return {
            "route_records": routes,
            "step_records": steps,
            "routes_present": routes > 0,
            "steps_present": steps > 0,
            "procedural_paths_complete": False,
            "admissibility_legally_verified": False,
            "historical_coverage_complete": False,
        }
