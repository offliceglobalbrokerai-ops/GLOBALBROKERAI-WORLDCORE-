"""Append-only register for historical court cases and their source evidence.

The register stores catalogue metadata only. It does not assert that a case is
complete, that a transcription is authoritative, or that a party identity is
correct. Restricted personal data must not be loaded without a documented basis.
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any


class HistoricalCaseRegisterError(ValueError):
    """Invalid historical case or evidence metadata."""


class HistoricalCaseRegister:
    CASE_TYPES = {
        "civil", "criminal", "ecclesiastical", "land", "inheritance",
        "debt", "property", "boundary", "appeal", "administrative",
        "disciplinary", "unknown",
    }
    CASE_STATUS = {
        "unknown", "pending", "decided", "settled", "withdrawn",
        "transferred", "fragmentary_record",
    }
    ACCESS = {"public", "restricted", "closed", "unknown"}
    EVIDENCE_TYPES = {
        "original_document", "register_entry", "certified_copy", "later_copy",
        "published_edition", "archival_finding_aid", "research_note",
        "ocr_text", "transcription",
    }
    EVIDENCE_STATUS = {
        "not_inspected", "catalogue_only", "image_seen", "transcribed",
        "reviewed_against_image", "verified_against_original",
    }

    def __init__(self, database: str | Path = ":memory:") -> None:
        self.database = str(database)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.database)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        return db

    def _initialize(self) -> None:
        with self._connect() as db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS historical_cases (
                case_id TEXT PRIMARY KEY,
                jurisdiction_id TEXT NOT NULL,
                court_id TEXT,
                court_name_original TEXT,
                archive_repository TEXT,
                fonds TEXT,
                inventory_reference TEXT,
                docket_number_original TEXT,
                docket_number_normalized TEXT,
                case_type TEXT NOT NULL,
                case_title TEXT NOT NULL,
                date_from TEXT,
                date_to TEXT,
                date_precision TEXT NOT NULL,
                status TEXT NOT NULL,
                access_status TEXT NOT NULL,
                source_ref TEXT NOT NULL,
                metadata_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS historical_case_parties (
                party_id TEXT PRIMARY KEY,
                case_id TEXT NOT NULL REFERENCES historical_cases(case_id),
                party_role TEXT NOT NULL,
                name_as_recorded TEXT,
                normalized_name TEXT,
                identity_status TEXT NOT NULL,
                access_status TEXT NOT NULL,
                source_ref TEXT NOT NULL,
                notes TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS historical_case_events (
                event_id TEXT PRIMARY KEY,
                case_id TEXT NOT NULL REFERENCES historical_cases(case_id),
                event_type TEXT NOT NULL,
                event_date TEXT,
                date_precision TEXT NOT NULL,
                description TEXT NOT NULL,
                source_ref TEXT NOT NULL,
                sequence_number INTEGER NOT NULL,
                UNIQUE(case_id, sequence_number)
            );
            CREATE TABLE IF NOT EXISTS historical_case_evidence (
                evidence_id TEXT PRIMARY KEY,
                case_id TEXT NOT NULL REFERENCES historical_cases(case_id),
                evidence_type TEXT NOT NULL,
                evidence_status TEXT NOT NULL,
                repository TEXT NOT NULL,
                fonds TEXT,
                locator TEXT NOT NULL,
                source_url TEXT,
                source_sha256 TEXT,
                transcription_sha256 TEXT,
                rights_status TEXT NOT NULL,
                rights_basis TEXT,
                inspected_by TEXT,
                inspected_at TEXT,
                notes TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS historical_case_links (
                link_id TEXT PRIMARY KEY,
                case_id TEXT NOT NULL REFERENCES historical_cases(case_id),
                target_type TEXT NOT NULL,
                target_id TEXT NOT NULL,
                relation_type TEXT NOT NULL,
                source_ref TEXT NOT NULL,
                evidence_excerpt TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_hcase_docket
                ON historical_cases(docket_number_normalized);
            CREATE INDEX IF NOT EXISTS idx_hcase_dates
                ON historical_cases(date_from, date_to);
            CREATE INDEX IF NOT EXISTS idx_hcase_court
                ON historical_cases(court_id, date_from);
            CREATE INDEX IF NOT EXISTS idx_hcase_events
                ON historical_case_events(case_id, sequence_number);
            CREATE TRIGGER IF NOT EXISTS hcase_no_update
            BEFORE UPDATE ON historical_cases
            BEGIN SELECT RAISE(ABORT, 'historical cases are append-only'); END;
            CREATE TRIGGER IF NOT EXISTS hcase_no_delete
            BEFORE DELETE ON historical_cases
            BEGIN SELECT RAISE(ABORT, 'historical cases are append-only'); END;
            CREATE TRIGGER IF NOT EXISTS hcase_party_no_update
            BEFORE UPDATE ON historical_case_parties
            BEGIN SELECT RAISE(ABORT, 'case parties are append-only'); END;
            CREATE TRIGGER IF NOT EXISTS hcase_party_no_delete
            BEFORE DELETE ON historical_case_parties
            BEGIN SELECT RAISE(ABORT, 'case parties are append-only'); END;
            CREATE TRIGGER IF NOT EXISTS hcase_event_no_update
            BEFORE UPDATE ON historical_case_events
            BEGIN SELECT RAISE(ABORT, 'case events are append-only'); END;
            CREATE TRIGGER IF NOT EXISTS hcase_event_no_delete
            BEFORE DELETE ON historical_case_events
            BEGIN SELECT RAISE(ABORT, 'case events are append-only'); END;
            CREATE TRIGGER IF NOT EXISTS hcase_evidence_no_update
            BEFORE UPDATE ON historical_case_evidence
            BEGIN SELECT RAISE(ABORT, 'case evidence is append-only'); END;
            CREATE TRIGGER IF NOT EXISTS hcase_evidence_no_delete
            BEFORE DELETE ON historical_case_evidence
            BEGIN SELECT RAISE(ABORT, 'case evidence is append-only'); END;
            """)
    
    @staticmethod
    def _required(data: dict[str, Any], key: str) -> str:
        value = data.get(key)
        if not isinstance(value, str) or not value.strip():
            raise HistoricalCaseRegisterError(f"{key} is required")
        return value.strip()

    @staticmethod
    def _date(value: Any, key: str) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str):
            raise HistoricalCaseRegisterError(f"{key} must be ISO date text")
        try:
            return date.fromisoformat(value).isoformat()
        except ValueError as exc:
            raise HistoricalCaseRegisterError(f"{key} must be YYYY-MM-DD") from exc

    @staticmethod
    def _sha(value: Any, key: str) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", value):
            raise HistoricalCaseRegisterError(f"{key} must be SHA-256 hex")
        return value.lower()

    def register_case(self, case: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(case, dict):
            raise HistoricalCaseRegisterError("case must be an object")
        case_id = self._required(case, "case_id")
        jurisdiction = self._required(case, "jurisdiction_id").upper()
        case_type = case.get("case_type", "unknown")
        status = case.get("status", "unknown")
        access = case.get("access_status", "unknown")
        precision = case.get("date_precision", "unknown")
        if case_type not in self.CASE_TYPES or status not in self.CASE_STATUS:
            raise HistoricalCaseRegisterError("invalid case_type or status")
        if access not in self.ACCESS:
            raise HistoricalCaseRegisterError("invalid access_status")
        if precision not in {"day", "month", "year", "range", "unknown"}:
            raise HistoricalCaseRegisterError("invalid date_precision")
        date_from = self._date(case.get("date_from"), "date_from")
        date_to = self._date(case.get("date_to"), "date_to")
        if date_from and date_to and date_to < date_from:
            raise HistoricalCaseRegisterError("date_to precedes date_from")
        if precision == "day" and (not date_from or date_from != date_to):
            raise HistoricalCaseRegisterError("day precision needs identical dates")
        source_ref = self._required(case, "source_ref")
        title = self._required(case, "case_title")
        metadata = case.get("metadata", {})
        if not isinstance(metadata, dict):
            raise HistoricalCaseRegisterError("metadata must be an object")
        created_at = datetime.now(timezone.utc).isoformat()
        values = (
            case_id, jurisdiction, case.get("court_id"), case.get("court_name_original"),
            case.get("archive_repository"), case.get("fonds"),
            case.get("inventory_reference"), case.get("docket_number_original"),
            case.get("docket_number_normalized"), case_type, title, date_from,
            date_to, precision, status, access, source_ref,
            json.dumps(metadata, sort_keys=True, ensure_ascii=False, allow_nan=False),
            created_at,
        )
        with self._connect() as db:
            try:
                db.execute("""
                    INSERT INTO historical_cases VALUES
                    (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """, values)
            except sqlite3.IntegrityError as exc:
                raise HistoricalCaseRegisterError("case_id already exists") from exc
        return {"case_id": case_id, "registered": True,
                "access_status": access, "source_verified": False}

    def add_party(self, party: dict[str, Any]) -> dict[str, Any]:
        party_id = self._required(party, "party_id")
        case_id = self._required(party, "case_id")
        role = self._required(party, "party_role")
        source_ref = self._required(party, "source_ref")
        access = party.get("access_status", "unknown")
        identity = party.get("identity_status", "unverified")
        if access not in self.ACCESS:
            raise HistoricalCaseRegisterError("invalid party access_status")
        if identity not in {"unverified", "recorded_only", "corroborated", "disputed"}:
            raise HistoricalCaseRegisterError("invalid identity_status")
        with self._connect() as db:
            parent = db.execute(
                "SELECT access_status FROM historical_cases WHERE case_id=?", (case_id,)
            ).fetchone()
            if parent is None:
                raise HistoricalCaseRegisterError("unknown case_id")
            if parent["access_status"] != "public" and access == "public":
                raise HistoricalCaseRegisterError("party access cannot exceed case access")
            try:
                db.execute("""
                    INSERT INTO historical_case_parties VALUES (?,?,?,?,?,?,?,?,?)
                """, (party_id, case_id, role, party.get("name_as_recorded"),
                      party.get("normalized_name"), identity, access, source_ref,
                      party.get("notes", "")))
            except sqlite3.IntegrityError as exc:
                raise HistoricalCaseRegisterError("party_id already exists") from exc
        return {"party_id": party_id, "registered": True, "identity_status": identity}

    def add_event(self, event: dict[str, Any]) -> dict[str, Any]:
        event_id = self._required(event, "event_id")
        case_id = self._required(event, "case_id")
        event_type = self._required(event, "event_type")
        description = self._required(event, "description")
        source_ref = self._required(event, "source_ref")
        event_date = self._date(event.get("event_date"), "event_date")
        precision = event.get("date_precision", "unknown")
        sequence = event.get("sequence_number")
        if precision not in {"day", "month", "year", "unknown"}:
            raise HistoricalCaseRegisterError("invalid event date_precision")
        if type(sequence) is not int or sequence < 1:
            raise HistoricalCaseRegisterError("sequence_number must be positive")
        with self._connect() as db:
            try:
                db.execute("""
                    INSERT INTO historical_case_events VALUES (?,?,?,?,?,?,?,?)
                """, (event_id, case_id, event_type, event_date, precision,
                      description, source_ref, sequence))
            except sqlite3.IntegrityError as exc:
                raise HistoricalCaseRegisterError("unknown case or duplicate event") from exc
        return {"event_id": event_id, "registered": True}

    def add_evidence(self, evidence: dict[str, Any]) -> dict[str, Any]:
        evidence_id = self._required(evidence, "evidence_id")
        case_id = self._required(evidence, "case_id")
        kind = evidence.get("evidence_type")
        status = evidence.get("evidence_status", "not_inspected")
        repository = self._required(evidence, "repository")
        locator = self._required(evidence, "locator")
        rights = evidence.get("rights_status", "unknown")
        if kind not in self.EVIDENCE_TYPES or status not in self.EVIDENCE_STATUS:
            raise HistoricalCaseRegisterError("invalid evidence type or status")
        if rights not in {"permitted", "restricted", "prohibited", "unknown"}:
            raise HistoricalCaseRegisterError("invalid rights_status")
        source_sha = self._sha(evidence.get("source_sha256"), "source_sha256")
        transcription_sha = self._sha(
            evidence.get("transcription_sha256"), "transcription_sha256"
        )
        if rights != "unknown" and not self._required(evidence, "rights_basis"):
            raise HistoricalCaseRegisterError("assessed rights need rights_basis")
        with self._connect() as db:
            try:
                db.execute("""
                    INSERT INTO historical_case_evidence VALUES
                    (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """, (evidence_id, case_id, kind, status, repository,
                      evidence.get("fonds"), locator, evidence.get("source_url"),
                      source_sha, transcription_sha, rights, evidence.get("rights_basis"),
                      evidence.get("inspected_by"), evidence.get("inspected_at"),
                      evidence.get("notes", "")))
            except sqlite3.IntegrityError as exc:
                raise HistoricalCaseRegisterError("unknown case or duplicate evidence_id") from exc
        return {"evidence_id": evidence_id, "registered": True,
                "evidence_status": status, "rights_status": rights}

    def get_case(self, case_id: str) -> dict[str, Any] | None:
        with self._connect() as db:
            row = db.execute("SELECT * FROM historical_cases WHERE case_id=?", (case_id,)).fetchone()
            if row is None:
                return None
            result = dict(row)
            result["metadata"] = json.loads(result.pop("metadata_json"))
            result["parties"] = [dict(x) for x in db.execute(
                "SELECT * FROM historical_case_parties WHERE case_id=? ORDER BY party_id",
                (case_id,)).fetchall()]
            result["events"] = [dict(x) for x in db.execute(
                "SELECT * FROM historical_case_events WHERE case_id=? ORDER BY sequence_number",
                (case_id,)).fetchall()]
            result["evidence"] = [dict(x) for x in db.execute(
                "SELECT * FROM historical_case_evidence WHERE case_id=? ORDER BY evidence_id",
                (case_id,)).fetchall()]
            return result

    def coverage_summary(self) -> dict[str, int]:
        with self._connect() as db:
            return {
                "cases": db.execute("SELECT COUNT(*) FROM historical_cases").fetchone()[0],
                "parties": db.execute("SELECT COUNT(*) FROM historical_case_parties").fetchone()[0],
                "events": db.execute("SELECT COUNT(*) FROM historical_case_events").fetchone()[0],
                "evidence_items": db.execute("SELECT COUNT(*) FROM historical_case_evidence").fetchone()[0],
            }
