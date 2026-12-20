"""Evidence-backed registry of courts and their historical jurisdiction."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import asdict, dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any


class CourtStructureError(ValueError):
    """Raised when court registry data is invalid or inconsistent."""


@dataclass(frozen=True)
class Court:
    court_id: str
    jurisdiction_id: str
    name: str
    court_type: str
    level: str
    source_ref: str
    source_url: str
    rights_status: str = "permitted"
    notes: str = ""


@dataclass(frozen=True)
class CourtVersion:
    version_id: str
    court_id: str
    valid_from: date
    valid_until: date | None
    territorial_scope: str
    subject_matter: tuple[str, ...]
    functional_competence: tuple[str, ...]
    source_ref: str
    source_sha256: str
    reviewed_by: str
    reviewed_at: datetime


@dataclass(frozen=True)
class CourtRelation:
    relation_id: str
    parent_court_id: str
    child_court_id: str
    relation_type: str
    valid_from: date
    valid_until: date | None
    source_ref: str
    source_sha256: str
    reviewed_by: str
    reviewed_at: datetime


def _iso_day(value: date | str, field: str) -> str:
    try:
        parsed = date.fromisoformat(value) if isinstance(value, str) else value
    except ValueError as exc:
        raise CourtStructureError(f"Invalid {field}") from exc
    if not isinstance(parsed, date) or isinstance(parsed, datetime):
        raise CourtStructureError(f"Invalid {field}")
    return parsed.isoformat()


def _aware(value: datetime) -> str:
    if value.tzinfo is None or value.utcoffset() is None:
        raise CourtStructureError("reviewed_at must be timezone-aware")
    return value.astimezone(timezone.utc).isoformat()


class LegalCourtStructureEngine:
    """SQLite registry; records are descriptive, not a legal competence ruling."""

    def __init__(self, database: str | Path = ":memory:") -> None:
        self.database = str(database)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def _initialize(self) -> None:
        with self._connect() as db:
            db.executescript(
                """
                CREATE TABLE IF NOT EXISTS courts (
                    court_id TEXT PRIMARY KEY,
                    jurisdiction_id TEXT NOT NULL,
                    name TEXT NOT NULL,
                    court_type TEXT NOT NULL,
                    level TEXT NOT NULL,
                    source_ref TEXT NOT NULL,
                    source_url TEXT NOT NULL,
                    rights_status TEXT NOT NULL,
                    notes TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS court_versions (
                    version_id TEXT PRIMARY KEY,
                    court_id TEXT NOT NULL REFERENCES courts(court_id),
                    valid_from TEXT NOT NULL,
                    valid_until TEXT,
                    territorial_scope TEXT NOT NULL,
                    subject_matter TEXT NOT NULL,
                    functional_competence TEXT NOT NULL,
                    source_ref TEXT NOT NULL,
                    source_sha256 TEXT NOT NULL,
                    reviewed_by TEXT NOT NULL,
                    reviewed_at TEXT NOT NULL,
                    CHECK(valid_until IS NULL OR valid_until > valid_from)
                );
                CREATE INDEX IF NOT EXISTS idx_court_versions_time
                    ON court_versions(court_id, valid_from, valid_until);
                CREATE TABLE IF NOT EXISTS court_relations (
                    relation_id TEXT PRIMARY KEY,
                    parent_court_id TEXT NOT NULL REFERENCES courts(court_id),
                    child_court_id TEXT NOT NULL REFERENCES courts(court_id),
                    relation_type TEXT NOT NULL,
                    valid_from TEXT NOT NULL,
                    valid_until TEXT,
                    source_ref TEXT NOT NULL,
                    source_sha256 TEXT NOT NULL,
                    reviewed_by TEXT NOT NULL,
                    reviewed_at TEXT NOT NULL,
                    CHECK(parent_court_id != child_court_id),
                    CHECK(valid_until IS NULL OR valid_until > valid_from)
                );
                CREATE INDEX IF NOT EXISTS idx_court_relations_time
                    ON court_relations(parent_court_id, child_court_id, valid_from);
                """
            )

    @staticmethod
    def _validate_source(source_ref: str, source_sha256: str,
                         reviewed_by: str, reviewed_at: datetime) -> None:
        if not source_ref.strip() or not reviewed_by.strip():
            raise CourtStructureError("Source and reviewer are required")
        if len(source_sha256) != 64:
            raise CourtStructureError("source_sha256 must be a SHA-256 hex digest")
        try:
            int(source_sha256, 16)
        except ValueError as exc:
            raise CourtStructureError("source_sha256 must be hexadecimal") from exc
        _aware(reviewed_at)

    def add_court(self, court: Court) -> Court:
        required = (court.court_id, court.jurisdiction_id, court.name,
                    court.court_type, court.level, court.source_ref, court.source_url)
        if any(not item.strip() for item in required):
            raise CourtStructureError("Court identity and source fields are required")
        if court.rights_status != "permitted":
            raise CourtStructureError("Court source rights must be permitted")
        with self._connect() as db:
            existing = db.execute(
                "SELECT * FROM courts WHERE court_id = ?", (court.court_id,)
            ).fetchone()
            values = tuple(asdict(court).values())
            if existing:
                if tuple(existing) != values:
                    raise CourtStructureError("Conflicting duplicate court_id")
                return court
            db.execute(
                """INSERT INTO courts VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                values,
            )
        return court

    def add_version(self, version: CourtVersion) -> CourtVersion:
        start = _iso_day(version.valid_from, "valid_from")
        end = _iso_day(version.valid_until, "valid_until") if version.valid_until else None
        self._validate_source(version.source_ref, version.source_sha256,
                              version.reviewed_by, version.reviewed_at)
        if not version.territorial_scope.strip():
            raise CourtStructureError("territorial_scope is required")
        if not version.subject_matter or not version.functional_competence:
            raise CourtStructureError("Competence classifications are required")
        with self._connect() as db:
            court = db.execute(
                "SELECT jurisdiction_id, rights_status FROM courts WHERE court_id = ?",
                (version.court_id,),
            ).fetchone()
            if court is None:
                raise CourtStructureError("Unknown court")
            if court["rights_status"] != "permitted":
                raise CourtStructureError("Court source rights are not permitted")
            duplicate = db.execute(
                "SELECT * FROM court_versions WHERE version_id = ?",
                (version.version_id,),
            ).fetchone()
            values = (
                version.version_id, version.court_id, start, end,
                version.territorial_scope, json.dumps(version.subject_matter),
                json.dumps(version.functional_competence), version.source_ref,
                version.source_sha256, version.reviewed_by, _aware(version.reviewed_at),
            )
            if duplicate:
                if tuple(duplicate) != values:
                    raise CourtStructureError("Conflicting duplicate version_id")
                return version
            overlaps = db.execute(
                """SELECT 1 FROM court_versions WHERE court_id = ?
                AND (? IS NULL OR valid_from < ?)
                AND (valid_until IS NULL OR valid_until > ?) LIMIT 1""",
                (version.court_id, end, end, start),
            ).fetchone()
            if overlaps:
                raise CourtStructureError("Overlapping court version intervals")
            db.execute("INSERT INTO court_versions VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                       values)
        return version

    def add_relation(self, relation: CourtRelation) -> CourtRelation:
        start = _iso_day(relation.valid_from, "valid_from")
        end = _iso_day(relation.valid_until, "valid_until") if relation.valid_until else None
        self._validate_source(relation.source_ref, relation.source_sha256,
                              relation.reviewed_by, relation.reviewed_at)
        allowed = {\n            "appeal_from", "administrative_supervision", "organizational_parent",\n            "predecessor_of", "merged_into", "split_into", "renamed_as",\n            "reorganized_as",\n        }
        if relation.relation_type not in allowed:
            raise CourtStructureError("Unsupported court relation type")
        if relation.parent_court_id == relation.child_court_id:
            raise CourtStructureError("A court cannot be related to itself")
        with self._connect() as db:
            courts = db.execute(
                "SELECT court_id, jurisdiction_id, rights_status FROM courts "
                "WHERE court_id IN (?, ?)",
                (relation.parent_court_id, relation.child_court_id),
            ).fetchall()
            if len(courts) != 2:
                raise CourtStructureError("Both courts must exist")
            if len({row["jurisdiction_id"] for row in courts}) != 1:
                raise CourtStructureError("Cross-jurisdiction court relation")
            if any(row["rights_status"] != "permitted" for row in courts):
                raise CourtStructureError("Court source rights are not permitted")
            duplicate = db.execute(
                "SELECT * FROM court_relations WHERE relation_id = ?",
                (relation.relation_id,),
            ).fetchone()
            values = (
                relation.relation_id, relation.parent_court_id,
                relation.child_court_id, relation.relation_type, start, end,
                relation.source_ref, relation.source_sha256, relation.reviewed_by,
                _aware(relation.reviewed_at),
            )
            if duplicate:
                if tuple(duplicate) != values:
                    raise CourtStructureError("Conflicting duplicate relation_id")
                return relation
            db.execute("INSERT INTO court_relations VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                       values)
        return relation

    def court_at(self, court_id: str, on_date: date | str) -> dict[str, Any] | None:
        day = _iso_day(on_date, "on_date")
        with self._connect() as db:
            row = db.execute(
                """SELECT * FROM court_versions WHERE court_id = ?
                AND valid_from <= ? AND (valid_until IS NULL OR ? < valid_until)
                ORDER BY valid_from DESC LIMIT 1""",
                (court_id, day, day),
            ).fetchone()
            if row is None:
                return None
            result = dict(row)
            result["subject_matter"] = json.loads(result["subject_matter"])
            result["functional_competence"] = json.loads(
                result["functional_competence"]
            )
            return result

    def list_courts(self, jurisdiction_id: str) -> list[dict[str, Any]]:
        with self._connect() as db:
            rows = db.execute(
                "SELECT * FROM courts WHERE jurisdiction_id = ? ORDER BY name",
                (jurisdiction_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    def list_relations(self, court_id: str, on_date: date | str) -> list[dict[str, Any]]:
        day = _iso_day(on_date, "on_date")
        with self._connect() as db:
            rows = db.execute(
                """SELECT * FROM court_relations
                WHERE (parent_court_id = ? OR child_court_id = ?)
                AND valid_from <= ? AND (valid_until IS NULL OR ? < valid_until)
                ORDER BY valid_from""",
                (court_id, court_id, day, day),
            ).fetchall()
        return [dict(row) for row in rows]

    def trace_historical_lineage(self, court_id: str) -> list[dict[str, Any]]:
        """Return the connected, source-backed succession/reorganization links.

        Relations are returned as recorded; this method does not infer that two
        institutions are legally identical or that jurisdiction transferred.
        """
        lineage_types = (
            "predecessor_of", "merged_into", "split_into",
            "renamed_as", "reorganized_as",
        )
        placeholders = ",".join("?" for _ in lineage_types)
        with self._connect() as db:
            exists = db.execute(
                "SELECT 1 FROM courts WHERE court_id = ?", (court_id,)
            ).fetchone()
            if exists is None:
                raise CourtStructureError("Unknown court")
            rows = db.execute(
                f"""SELECT * FROM court_relations
                WHERE relation_type IN ({placeholders})
                ORDER BY valid_from, relation_id""",
                lineage_types,
            ).fetchall()
        # Traverse both directions so the caller can start at an old or new court.
        connected = {court_id}
        selected: dict[str, dict[str, Any]] = {}
        changed = True
        while changed:
            changed = False
            for row in rows:
                source = row["parent_court_id"]
                target = row["child_court_id"]
                if source in connected or target in connected:
                    selected[row["relation_id"]] = dict(row)
                    before = len(connected)
                    connected.add(source)
                    connected.add(target)
                    changed = changed or len(connected) != before
        return [selected[key] for key in sorted(
            selected, key=lambda key: (selected[key]["valid_from"], key)
        )]

    def coverage_status(self) -> dict[str, bool]:
        with self._connect() as db:
            courts = db.execute("SELECT COUNT(*) FROM courts").fetchone()[0]
            versions = db.execute("SELECT COUNT(*) FROM court_versions").fetchone()[0]
        return {
            "court_records_present": courts > 0,
            "court_versions_present": versions > 0,
            "court_structure_complete": False,
            "competence_legally_verified": False,
            "historical_coverage_complete": False,
        }
