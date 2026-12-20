"""Evidence-backed temporal registry of court competence rules.

This module stores reviewed rule metadata. It does not decide legal venue or
competence for a real case and never treats an incomplete rule set as exhaustive.
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import asdict, dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any


class CourtCompetenceError(ValueError):
    """Raised when competence rule metadata is invalid."""


@dataclass(frozen=True)
class CompetenceRule:
    rule_id: str
    jurisdiction_id: str
    court_id: str
    competence_type: str
    subject_matter: str
    case_category: str
    territorial_scope: str
    procedural_stage: str
    valid_from: date
    valid_until: date | None
    source_ref: str
    source_sha256: str
    source_excerpt: str
    reviewed_by: str
    reviewed_at: datetime
    exception_metadata: dict[str, Any] | None = None


@dataclass(frozen=True)
class CompetenceRelation:
    relation_id: str
    jurisdiction_id: str
    source_court_id: str
    target_court_id: str
    relation_type: str
    valid_from: date
    valid_until: date | None
    source_ref: str
    source_sha256: str
    source_excerpt: str
    reviewed_by: str
    reviewed_at: datetime


def _day(value: date | str, field: str) -> str:
    try:
        result = date.fromisoformat(value) if isinstance(value, str) else value
    except ValueError as exc:
        raise CourtCompetenceError(f"Invalid {field}") from exc
    if not isinstance(result, date) or isinstance(result, datetime):
        raise CourtCompetenceError(f"Invalid {field}")
    return result.isoformat()


def _timestamp(value: datetime) -> str:
    if value.tzinfo is None or value.utcoffset() is None:
        raise CourtCompetenceError("reviewed_at must be timezone-aware")
    return value.astimezone(timezone.utc).isoformat()


def _source(ref: str, digest: str, excerpt: str,
            reviewer: str, reviewed_at: datetime) -> None:
    if not all(item.strip() for item in (ref, excerpt, reviewer)):
        raise CourtCompetenceError("Source reference, excerpt and reviewer are required")
    if len(digest) != 64:
        raise CourtCompetenceError("source_sha256 must be a SHA-256 digest")
    try:
        int(digest, 16)
    except ValueError as exc:
        raise CourtCompetenceError("source_sha256 must be hexadecimal") from exc
    _timestamp(reviewed_at)


class LegalCourtCompetenceEngine:
    """Stores temporal competence rules and returns evidence-qualified candidates."""

    RULE_TYPES = {
        "subject_matter", "territorial", "functional", "appellate",
        "cassation", "exclusive", "special_agency", "delegated",
    }
    RELATION_TYPES = {
        "appeal_to", "cassation_to", "delegates_to", "exclusive_over",
        "reviewed_by",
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
                CREATE TABLE IF NOT EXISTS competence_rules (
                    rule_id TEXT PRIMARY KEY,
                    jurisdiction_id TEXT NOT NULL,
                    court_id TEXT NOT NULL,
                    competence_type TEXT NOT NULL,
                    subject_matter TEXT NOT NULL,
                    case_category TEXT NOT NULL,
                    territorial_scope TEXT NOT NULL,
                    procedural_stage TEXT NOT NULL,
                    valid_from TEXT NOT NULL,
                    valid_until TEXT,
                    source_ref TEXT NOT NULL,
                    source_sha256 TEXT NOT NULL,
                    source_excerpt TEXT NOT NULL,
                    reviewed_by TEXT NOT NULL,
                    reviewed_at TEXT NOT NULL,
                    exception_metadata TEXT NOT NULL,
                    CHECK(valid_until IS NULL OR valid_until > valid_from)
                );
                CREATE INDEX IF NOT EXISTS idx_competence_lookup
                    ON competence_rules(jurisdiction_id, competence_type,
                    subject_matter, case_category, valid_from, valid_until);
                CREATE TABLE IF NOT EXISTS competence_relations (
                    relation_id TEXT PRIMARY KEY,
                    jurisdiction_id TEXT NOT NULL,
                    source_court_id TEXT NOT NULL,
                    target_court_id TEXT NOT NULL,
                    relation_type TEXT NOT NULL,
                    valid_from TEXT NOT NULL,
                    valid_until TEXT,
                    source_ref TEXT NOT NULL,
                    source_sha256 TEXT NOT NULL,
                    source_excerpt TEXT NOT NULL,
                    reviewed_by TEXT NOT NULL,
                    reviewed_at TEXT NOT NULL,
                    CHECK(source_court_id != target_court_id),
                    CHECK(valid_until IS NULL OR valid_until > valid_from)
                );
                CREATE INDEX IF NOT EXISTS idx_competence_relations
                    ON competence_relations(jurisdiction_id, source_court_id,
                    relation_type, valid_from, valid_until);
                """
            )

    def add_rule(self, rule: CompetenceRule) -> CompetenceRule:
        start = _day(rule.valid_from, "valid_from")
        end = _day(rule.valid_until, "valid_until") if rule.valid_until else None
        if rule.competence_type not in self.RULE_TYPES:
            raise CourtCompetenceError("Unsupported competence_type")
        required = (
            rule.rule_id, rule.jurisdiction_id, rule.court_id,
            rule.subject_matter, rule.case_category, rule.territorial_scope,
            rule.procedural_stage,
        )
        if any(not item.strip() for item in required):
            raise CourtCompetenceError("Rule identity and scope fields are required")
        _source(rule.source_ref, rule.source_sha256, rule.source_excerpt,
                rule.reviewed_by, rule.reviewed_at)
        exceptions = json.dumps(rule.exception_metadata or {}, sort_keys=True)
        values = (
            rule.rule_id, rule.jurisdiction_id, rule.court_id,
            rule.competence_type, rule.subject_matter, rule.case_category,
            rule.territorial_scope, rule.procedural_stage, start, end,
            rule.source_ref, rule.source_sha256, rule.source_excerpt,
            rule.reviewed_by, _timestamp(rule.reviewed_at), exceptions,
        )
        with self._connect() as db:
            duplicate = db.execute(
                "SELECT * FROM competence_rules WHERE rule_id = ?", (rule.rule_id,)
            ).fetchone()
            if duplicate:
                if tuple(duplicate) != values:
                    raise CourtCompetenceError("Conflicting duplicate rule_id")
                return rule
            overlap = db.execute(
                """SELECT 1 FROM competence_rules
                WHERE jurisdiction_id = ? AND court_id = ?
                AND competence_type = ? AND subject_matter = ?
                AND case_category = ? AND territorial_scope = ?
                AND procedural_stage = ?
                AND (? IS NULL OR valid_from < ?)
                AND (valid_until IS NULL OR valid_until > ?)
                LIMIT 1""",
                (rule.jurisdiction_id, rule.court_id, rule.competence_type,
                 rule.subject_matter, rule.case_category, rule.territorial_scope,
                 rule.procedural_stage, end, end, start),
            ).fetchone()
            if overlap:
                raise CourtCompetenceError("Overlapping competence rule intervals")
            db.execute("INSERT INTO competence_rules VALUES (?, ?, ?, ?, ?, ?, ?, ?, "
                       "?, ?, ?, ?, ?, ?, ?, ?)", values)
        return rule

    def add_relation(self, relation: CompetenceRelation) -> CompetenceRelation:
        start = _day(relation.valid_from, "valid_from")
        end = _day(relation.valid_until, "valid_until") if relation.valid_until else None
        if relation.relation_type not in self.RELATION_TYPES:
            raise CourtCompetenceError("Unsupported relation_type")
        if not relation.jurisdiction_id.strip() or not relation.source_court_id.strip():
            raise CourtCompetenceError("Jurisdiction and source court are required")
        if not relation.target_court_id.strip() or (
            relation.source_court_id == relation.target_court_id
        ):
            raise CourtCompetenceError("Distinct source and target courts are required")
        _source(relation.source_ref, relation.source_sha256, relation.source_excerpt,
                relation.reviewed_by, relation.reviewed_at)
        values = (
            relation.relation_id, relation.jurisdiction_id,
            relation.source_court_id, relation.target_court_id,
            relation.relation_type, start, end, relation.source_ref,
            relation.source_sha256, relation.source_excerpt, relation.reviewed_by,
            _timestamp(relation.reviewed_at),
        )
        with self._connect() as db:
            duplicate = db.execute(
                "SELECT * FROM competence_relations WHERE relation_id = ?",
                (relation.relation_id,),
            ).fetchone()
            if duplicate:
                if tuple(duplicate) != values:
                    raise CourtCompetenceError("Conflicting duplicate relation_id")
                return relation
            db.execute("INSERT INTO competence_relations VALUES "
                       "(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", values)
        return relation

    def candidates(
        self,
        jurisdiction_id: str,
        on_date: date | str,
        subject_matter: str,
        case_category: str,
        territorial_scope: str,
        procedural_stage: str,
    ) -> dict[str, Any]:
        day = _day(on_date, "on_date")
        with self._connect() as db:
            rows = db.execute(
                """SELECT * FROM competence_rules
                WHERE jurisdiction_id = ? AND subject_matter = ?
                AND case_category = ? AND territorial_scope = ?
                AND procedural_stage = ? AND valid_from <= ?
                AND (valid_until IS NULL OR ? < valid_until)
                ORDER BY competence_type, court_id""",
                (jurisdiction_id, subject_matter, case_category,
                 territorial_scope, procedural_stage, day, day),
            ).fetchall()
        candidates = [dict(row) for row in rows]
        for item in candidates:
            item["exception_metadata"] = json.loads(item["exception_metadata"])
        return {
            "jurisdiction_id": jurisdiction_id,
            "date": day,
            "candidates": candidates,
            "candidate_count": len(candidates),
            "legal_competence_determined": False,
            "manual_legal_review_required": True,
            "coverage_exhaustive": False,
        }

    def list_relations(
        self, jurisdiction_id: str, court_id: str, on_date: date | str
    ) -> list[dict[str, Any]]:
        day = _day(on_date, "on_date")
        with self._connect() as db:
            rows = db.execute(
                """SELECT * FROM competence_relations
                WHERE jurisdiction_id = ? AND
                (source_court_id = ? OR target_court_id = ?)
                AND valid_from <= ? AND (valid_until IS NULL OR ? < valid_until)
                ORDER BY relation_type, source_court_id""",
                (jurisdiction_id, court_id, court_id, day, day),
            ).fetchall()
        return [dict(row) for row in rows]

    def coverage_status(self) -> dict[str, bool | int]:
        with self._connect() as db:
            rules = db.execute("SELECT COUNT(*) FROM competence_rules").fetchone()[0]
            relations = db.execute(
                "SELECT COUNT(*) FROM competence_relations"
            ).fetchone()[0]
        return {
            "rule_records": rules,
            "relation_records": relations,
            "rules_present": rules > 0,
            "relations_present": relations > 0,
            "competence_legally_determined": False,
            "historical_coverage_complete": False,
            "exceptions_exhaustive": False,
        }
