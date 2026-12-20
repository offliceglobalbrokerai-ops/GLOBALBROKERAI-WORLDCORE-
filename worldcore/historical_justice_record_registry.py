"""Historical justice archive registry with provenance and sentence-level indexing.

Stores metadata and reviewed transcriptions supplied by an authorized importer.
It does not discover archives, grant access to restricted files, or establish
that the historical record is complete or legally authoritative.
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from datetime import date
from typing import Any


class HistoricalJusticeArchiveError(ValueError):
    """Invalid historical justice record or text-unit metadata."""


class HistoricalJusticeRecordRegistry:
    SCHEMA_ID = "GLOBALBROKERAI-HISTORICAL-JUSTICE-ARCHIVE"
    SCHEMA_VERSION = "1.0.0"
    ACCESS = {"public", "restricted", "closed", "unknown"}
    RIGHTS = {"permitted", "restricted", "prohibited", "unknown"}
    DATE_PRECISION = {"day", "month", "year", "unknown"}
    RECORD_TYPES = {
        "court_register", "case_file", "judgment", "order", "protocol",
        "minutes", "deposition", "submission", "land_register",
        "court_correspondence", "other",
    }
    TRANSCRIPTION_METHODS = {"human", "ocr", "machine_transcription", "mixed"}
    VERIFICATION = {"unreviewed", "reviewed", "verified_against_original"}

    def __init__(self, database: str = ":memory:"):
        self._db = sqlite3.connect(database)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA foreign_keys=ON")
        self._initialize()

    def close(self) -> None:
        self._db.close()

    def _initialize(self) -> None:
        self._db.executescript("""
        CREATE TABLE IF NOT EXISTS historical_justice_records (
            record_id TEXT PRIMARY KEY,
            jurisdiction_id TEXT NOT NULL,
            court_id TEXT,
            court_name TEXT,
            archive_repository TEXT NOT NULL,
            fonds TEXT,
            inventory_reference TEXT,
            physical_locator TEXT,
            docket_number_raw TEXT,
            docket_number_normalized TEXT,
            record_type TEXT NOT NULL,
            title TEXT NOT NULL,
            date_from TEXT,
            date_to TEXT,
            date_precision TEXT NOT NULL,
            language TEXT,
            archive_ref TEXT NOT NULL,
            source_url TEXT,
            original_sha256 TEXT,
            access_status TEXT NOT NULL,
            rights_status TEXT NOT NULL,
            rights_basis TEXT,
            metadata_status TEXT NOT NULL,
            metadata_json TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS historical_justice_text_units (
            unit_id TEXT PRIMARY KEY,
            record_id TEXT NOT NULL REFERENCES historical_justice_records(record_id),
            unit_type TEXT NOT NULL,
            sequence_number INTEGER NOT NULL,
            page_or_folio TEXT NOT NULL,
            source_locator TEXT NOT NULL,
            exact_text TEXT NOT NULL,
            text_sha256 TEXT NOT NULL,
            language TEXT NOT NULL,
            transcription_method TEXT NOT NULL,
            verification_status TEXT NOT NULL,
            reviewer TEXT,
            reviewed_at TEXT,
            UNIQUE(record_id, unit_type, sequence_number)
        );
        CREATE INDEX IF NOT EXISTS idx_hja_docket
            ON historical_justice_records(docket_number_normalized);
        CREATE INDEX IF NOT EXISTS idx_hja_dates
            ON historical_justice_records(date_from, date_to);
        CREATE INDEX IF NOT EXISTS idx_hja_fonds
            ON historical_justice_records(archive_repository, fonds);
        CREATE INDEX IF NOT EXISTS idx_hja_text_record
            ON historical_justice_text_units(record_id, sequence_number);
        CREATE TRIGGER IF NOT EXISTS hja_records_no_update
        BEFORE UPDATE ON historical_justice_records
        BEGIN SELECT RAISE(ABORT, 'historical justice records are append-only'); END;
        CREATE TRIGGER IF NOT EXISTS hja_records_no_delete
        BEFORE DELETE ON historical_justice_records
        BEGIN SELECT RAISE(ABORT, 'historical justice records are append-only'); END;
        CREATE TRIGGER IF NOT EXISTS hja_units_no_update
        BEFORE UPDATE ON historical_justice_text_units
        BEGIN SELECT RAISE(ABORT, 'historical text units are append-only'); END;
        CREATE TRIGGER IF NOT EXISTS hja_units_no_delete
        BEFORE DELETE ON historical_justice_text_units
        BEGIN SELECT RAISE(ABORT, 'historical text units are append-only'); END;
        """)
        self._db.commit()

    @staticmethod
    def _required_text(data: dict[str, Any], key: str) -> str:
        value = data.get(key)
        if not isinstance(value, str) or not value.strip():
            raise HistoricalJusticeArchiveError(f"{key} is required")
        return value.strip()

    @staticmethod
    def _date(value: Any, key: str) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str):
            raise HistoricalJusticeArchiveError(f"{key} must be ISO date text")
        try:
            return date.fromisoformat(value).isoformat()
        except ValueError as exc:
            raise HistoricalJusticeArchiveError(f"{key} must be YYYY-MM-DD") from exc

    @staticmethod
    def _sha(value: Any, key: str, optional: bool = True) -> str | None:
        if value is None and optional:
            return None
        if not isinstance(value, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", value):
            raise HistoricalJusticeArchiveError(f"{key} must be a 64-character SHA-256")
        return value.lower()

    def register_record(self, record: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(record, dict):
            raise HistoricalJusticeArchiveError("record must be an object")
        record_id = self._required_text(record, "record_id")
        jurisdiction = self._required_text(record, "jurisdiction_id").upper()
        repository = self._required_text(record, "archive_repository")
        archive_ref = self._required_text(record, "archive_ref")
        title = self._required_text(record, "title")
        record_type = self._required_text(record, "record_type")
        if record_type not in self.RECORD_TYPES:
            raise HistoricalJusticeArchiveError("unsupported record_type")
        access = record.get("access_status", "unknown")
        rights = record.get("rights_status", "unknown")
        precision = record.get("date_precision", "unknown")
        if access not in self.ACCESS or rights not in self.RIGHTS or precision not in self.DATE_PRECISION:
            raise HistoricalJusticeArchiveError("invalid access, rights or date precision")
        date_from = self._date(record.get("date_from"), "date_from")
        date_to = self._date(record.get("date_to"), "date_to")
        if date_from and date_to and date_from > date_to:
            raise HistoricalJusticeArchiveError("date_from must not be after date_to")
        if precision == "day" and (not date_from or date_from != date_to):
            raise HistoricalJusticeArchiveError("day precision requires identical date_from and date_to")
        if rights != "unknown" and not self._required_text(record, "rights_basis"):
            raise HistoricalJusticeArchiveError("rights_basis is required for assessed rights")
        digest = self._sha(record.get("original_sha256"), "original_sha256")
        metadata = record.get("metadata", {})
        if not isinstance(metadata, dict):
            raise HistoricalJusticeArchiveError("metadata must be an object")
        payload = (
            record_id, jurisdiction, record.get("court_id"), record.get("court_name"),
            repository, record.get("fonds"), record.get("inventory_reference"),
            record.get("physical_locator"), record.get("docket_number_raw"),
            record.get("docket_number_normalized"), record_type, title, date_from,
            date_to, precision, record.get("language"), archive_ref,
            record.get("source_url"), digest, access, rights, record.get("rights_basis"),
            record.get("metadata_status", "unreviewed"),
            json.dumps(metadata, sort_keys=True, ensure_ascii=False, allow_nan=False),
        )
        try:
            self._db.execute("""
                INSERT INTO historical_justice_records VALUES
                (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """, payload)
            self._db.commit()
        except sqlite3.IntegrityError as exc:
            self._db.rollback()
            raise HistoricalJusticeArchiveError("record_id already exists or record violates schema") from exc
        return {"record_id": record_id, "registered": True, "access_status": access,
                "rights_status": rights, "original_content_verified": False}

    def add_text_unit(self, unit: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(unit, dict):
            raise HistoricalJusticeArchiveError("text unit must be an object")
        unit_id = self._required_text(unit, "unit_id")
        record_id = self._required_text(unit, "record_id")
        unit_type = self._required_text(unit, "unit_type")
        exact_text = self._required_text(unit, "exact_text")
        page = self._required_text(unit, "page_or_folio")
        locator = self._required_text(unit, "source_locator")
        language = self._required_text(unit, "language")
        method = unit.get("transcription_method", "human")
        verification = unit.get("verification_status", "unreviewed")
        sequence = unit.get("sequence_number")
        if type(sequence) is not int or sequence < 1:
            raise HistoricalJusticeArchiveError("sequence_number must be a positive integer")
        if method not in self.TRANSCRIPTION_METHODS or verification not in self.VERIFICATION:
            raise HistoricalJusticeArchiveError("invalid transcription or verification status")
        parent = self._db.execute(
            "SELECT access_status FROM historical_justice_records WHERE record_id=?",
            (record_id,),
        ).fetchone()
        if parent is None:
            raise HistoricalJusticeArchiveError("parent record does not exist")
        if parent["access_status"] != "public":
            raise HistoricalJusticeArchiveError("text storage requires public access status")
        if verification == "verified_against_original":
            self._required_text(unit, "reviewer")
            self._required_text(unit, "reviewed_at")
        digest = hashlib.sha256(exact_text.encode("utf-8")).hexdigest()
        try:
            self._db.execute("""
                INSERT INTO historical_justice_text_units VALUES
                (?,?,?,?,?,?,?,?,?,?,?,?,?)
            """, (unit_id, record_id, unit_type, sequence, page, locator,
                  exact_text, digest, language, method, verification,
                  unit.get("reviewer"), unit.get("reviewed_at")))
            self._db.commit()
        except sqlite3.IntegrityError as exc:
            self._db.rollback()
            raise HistoricalJusticeArchiveError("unit ID or record sequence already exists") from exc
        return {"unit_id": unit_id, "text_sha256": digest,
                "verification_status": verification}

    def get_record(self, record_id: str) -> dict[str, Any] | None:
        row = self._db.execute(
            "SELECT * FROM historical_justice_records WHERE record_id=?", (record_id,)
        ).fetchone()
        return dict(row) if row else None

    def list_text_units(self, record_id: str) -> list[dict[str, Any]]:
        rows = self._db.execute("""
            SELECT * FROM historical_justice_text_units
            WHERE record_id=? ORDER BY sequence_number
        """, (record_id,)).fetchall()
        return [dict(row) for row in rows]

    def coverage_summary(self) -> dict[str, Any]:
        records = self._db.execute(
            "SELECT COUNT(*) FROM historical_justice_records"
        ).fetchone()[0]
        units = self._db.execute(
            "SELECT COUNT(*) FROM historical_justice_text_units"
        ).fetchone()[0]
        unknown_dates = self._db.execute(
            "SELECT COUNT(*) FROM historical_justice_records WHERE date_precision='unknown'"
        ).fetchone()[0]
        return {
            "record_count": records, "text_unit_count": units,
            "records_with_unknown_dates": unknown_dates,
            "historical_coverage_complete": False,
            "archive_discovery_complete": False,
            "original_content_verified": False,
        }
