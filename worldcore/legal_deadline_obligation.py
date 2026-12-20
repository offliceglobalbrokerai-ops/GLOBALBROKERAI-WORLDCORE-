"""Evidence-linked register of legal obligations and deadline determinations.

The engine stores reviewed deadline results supplied by an authorized caller. It does not
calculate legal deadlines, interpret statutory triggers, or decide whether a deadline is met.
"""
from __future__ import annotations

import hashlib
import sqlite3
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from threading import RLock
from typing import Any
from uuid import uuid4

from .legal_raw_archive import LegalRawArchive


@dataclass(frozen=True)
class LegalObligation:
    jurisdiction_id: str
    act_id: str
    provision_id: str
    obligation_type: str
    title: str
    applies_to: str
    trigger_description: str
    deadline_basis: str
    deadline_unit: str
    effective_from: str
    effective_until: str | None
    source_archive_id: str
    source_excerpt: str
    extraction_method: str
    reviewed_by: str
    reviewed_at: str
    version_id: str | None = None
    notes: str | None = None


@dataclass(frozen=True)
class DeadlineDetermination:
    obligation_record_id: str
    trigger_date: str
    due_date: str
    calculation_method: str
    calculation_basis: str
    reviewed_by: str
    reviewed_at: str
    source_archive_id: str
    source_excerpt: str
    notes: str | None = None


@dataclass(frozen=True)
class DeadlineEvent:
    determination_id: str
    event_type: str
    event_date: str
    resulting_due_date: str | None
    explanation: str
    source_archive_id: str
    source_excerpt: str
    reviewed_by: str
    reviewed_at: str


class LegalDeadlineObligationEngine:
    """Append-only obligation, deadline determination, and deadline-event register."""

    _OBLIGATION_TYPES = {
        "filing", "payment", "notification", "response", "recordkeeping",
        "renewal", "reporting", "application", "other",
    }
    _DEADLINE_UNITS = {
        "calendar_days", "business_days", "weeks", "months", "years",
        "fixed_date", "event_based", "unspecified",
    }
    _EVENT_TYPES = {
        "extension", "suspension", "resumption", "interruption",
        "correction", "completion", "cancellation", "other",
    }

    def __init__(
        self, archive: LegalRawArchive,
        database_path: str | Path = "data/worldcore.db",
    ) -> None:
        self.archive = archive
        self.database_path = str(database_path)
        self._lock = RLock()
        self._memory_connection = None
        if self.database_path == ":memory:":
            self._memory_connection = sqlite3.connect(":memory:", timeout=30)
            self._memory_connection.row_factory = sqlite3.Row
        else:
            Path(self.database_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        with self._lock, self._connect() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS legal_obligations (
                    record_id TEXT PRIMARY KEY,
                    jurisdiction_id TEXT NOT NULL,
                    act_id TEXT NOT NULL,
                    provision_id TEXT NOT NULL,
                    obligation_type TEXT NOT NULL,
                    title TEXT NOT NULL,
                    applies_to TEXT NOT NULL,
                    trigger_description TEXT NOT NULL,
                    deadline_basis TEXT NOT NULL,
                    deadline_unit TEXT NOT NULL,
                    effective_from TEXT NOT NULL,
                    effective_until TEXT,
                    source_archive_id TEXT NOT NULL,
                    source_sha256 TEXT NOT NULL,
                    source_excerpt TEXT NOT NULL,
                    excerpt_sha256 TEXT NOT NULL,
                    extraction_method TEXT NOT NULL,
                    reviewed_by TEXT NOT NULL,
                    reviewed_at TEXT NOT NULL,
                    version_id TEXT,
                    notes TEXT,
                    recorded_at TEXT NOT NULL,
                    UNIQUE(jurisdiction_id, act_id, provision_id, source_archive_id,
                           excerpt_sha256, effective_from),
                    CHECK(effective_until IS NULL OR effective_until > effective_from)
                )
            """)
            db.execute("""
                CREATE INDEX IF NOT EXISTS idx_legal_obligations_scope
                ON legal_obligations(jurisdiction_id, act_id, provision_id, effective_from)
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS legal_deadline_determinations (
                    determination_id TEXT PRIMARY KEY,
                    obligation_record_id TEXT NOT NULL,
                    trigger_date TEXT NOT NULL,
                    due_date TEXT NOT NULL,
                    calculation_method TEXT NOT NULL,
                    calculation_basis TEXT NOT NULL,
                    reviewed_by TEXT NOT NULL,
                    reviewed_at TEXT NOT NULL,
                    source_archive_id TEXT NOT NULL,
                    source_sha256 TEXT NOT NULL,
                    source_excerpt TEXT NOT NULL,
                    excerpt_sha256 TEXT NOT NULL,
                    notes TEXT,
                    recorded_at TEXT NOT NULL,
                    FOREIGN KEY(obligation_record_id) REFERENCES legal_obligations(record_id)
                )
            """)
            db.execute("""
                CREATE INDEX IF NOT EXISTS idx_deadline_determinations_due
                ON legal_deadline_determinations(due_date, obligation_record_id)
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS legal_deadline_events (
                    event_id TEXT PRIMARY KEY,
                    determination_id TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    event_date TEXT NOT NULL,
                    resulting_due_date TEXT,
                    explanation TEXT NOT NULL,
                    source_archive_id TEXT NOT NULL,
                    source_sha256 TEXT NOT NULL,
                    source_excerpt TEXT NOT NULL,
                    excerpt_sha256 TEXT NOT NULL,
                    reviewed_by TEXT NOT NULL,
                    reviewed_at TEXT NOT NULL,
                    recorded_at TEXT NOT NULL,
                    FOREIGN KEY(determination_id)
                        REFERENCES legal_deadline_determinations(determination_id)
                )
            """)
            db.execute("""
                CREATE INDEX IF NOT EXISTS idx_deadline_events_determination
                ON legal_deadline_events(determination_id, event_date, event_id)
            """)

    def _connect(self) -> sqlite3.Connection:
        if self._memory_connection is not None:
            return self._memory_connection
        db = sqlite3.connect(self.database_path, timeout=30)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        return db

    @staticmethod
    def _date(value: str, field: str) -> str:
        if not isinstance(value, str):
            raise ValueError(f"{field} must be YYYY-MM-DD")
        try:
            parsed = date.fromisoformat(value)
        except ValueError as exc:
            raise ValueError(f"{field} must be YYYY-MM-DD") from exc
        if parsed.isoformat() != value:
            raise ValueError(f"{field} must be canonical YYYY-MM-DD")
        return value

    @staticmethod
    def _required(value: str, field: str, limit: int = 4000) -> str:
        if not isinstance(value, str) or not value.strip() or len(value) > limit:
            raise ValueError(f"{field} must contain 1..{limit} characters")
        return value.strip()

    @staticmethod
    def _reviewed_at(value: str) -> str:
        if not isinstance(value, str):
            raise ValueError("reviewed_at must be timezone-aware ISO-8601")
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("reviewed_at must be timezone-aware ISO-8601") from exc
        if parsed.tzinfo is None or parsed > datetime.now(timezone.utc):
            raise ValueError("reviewed_at must be past or present and timezone-aware")
        return parsed.astimezone(timezone.utc).isoformat()

    def _source(self, archive_id: str, jurisdiction_id: str) -> dict[str, Any]:
        source = self.archive.get(archive_id)
        if source is None:
            raise LookupError("source archive document does not exist")
        if source["jurisdiction_id"] != jurisdiction_id:
            raise ValueError("source archive jurisdiction mismatch")
        if source["rights_status"] != "permitted":
            raise PermissionError("source archive rights must be permitted")
        return source

    def add_obligation(self, item: LegalObligation) -> dict[str, Any]:
        jurisdiction = self._required(item.jurisdiction_id, "jurisdiction_id", 200)
        act = self._required(item.act_id, "act_id", 200)
        provision = self._required(item.provision_id, "provision_id", 200)
        kind = self._required(item.obligation_type, "obligation_type", 100)
        if kind not in self._OBLIGATION_TYPES:
            raise ValueError("unsupported obligation_type")
        title = self._required(item.title, "title", 1000)
        applies_to = self._required(item.applies_to, "applies_to", 4000)
        trigger = self._required(item.trigger_description, "trigger_description", 4000)
        basis = self._required(item.deadline_basis, "deadline_basis", 4000)
        unit = self._required(item.deadline_unit, "deadline_unit", 100)
        if unit not in self._DEADLINE_UNITS:
            raise ValueError("unsupported deadline_unit")
        start = self._date(item.effective_from, "effective_from")
        end = self._date(item.effective_until, "effective_until") if item.effective_until else None
        if end is not None and end <= start:
            raise ValueError("effective_until must be later than effective_from")
        excerpt = self._required(item.source_excerpt, "source_excerpt", 20000)
        method = self._required(item.extraction_method, "extraction_method", 500)
        reviewer = self._required(item.reviewed_by, "reviewed_by", 500)
        reviewed_at = self._reviewed_at(item.reviewed_at)
        version_id = (
            self._required(item.version_id, "version_id", 200)
            if item.version_id is not None else None
        )
        notes = item.notes
        if notes is not None and (not isinstance(notes, str) or len(notes) > 4000):
            raise ValueError("notes must be at most 4000 characters")
        source = self._source(item.source_archive_id, jurisdiction)
        excerpt_hash = hashlib.sha256(excerpt.encode("utf-8")).hexdigest()
        now = datetime.now(timezone.utc).isoformat()
        record_id = str(uuid4())
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            duplicate = db.execute("""
                SELECT * FROM legal_obligations
                WHERE jurisdiction_id=? AND act_id=? AND provision_id=?
                  AND source_archive_id=? AND excerpt_sha256=? AND effective_from=?
            """, (jurisdiction, act, provision, item.source_archive_id,
                  excerpt_hash, start)).fetchone()
            if duplicate is not None:
                db.commit()
                return dict(duplicate)
            db.execute("""
                INSERT INTO legal_obligations (
                    record_id, jurisdiction_id, act_id, provision_id, obligation_type,
                    title, applies_to, trigger_description, deadline_basis, deadline_unit,
                    effective_from, effective_until, source_archive_id, source_sha256,
                    source_excerpt, excerpt_sha256, extraction_method, reviewed_by,
                    reviewed_at, version_id, notes, recorded_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                record_id, jurisdiction, act, provision, kind, title, applies_to,
                trigger, basis, unit, start, end, item.source_archive_id,
                source["content_sha256"], excerpt, excerpt_hash, method, reviewer,
                reviewed_at, version_id, notes, now,
            ))
            row = db.execute(
                "SELECT * FROM legal_obligations WHERE record_id=?", (record_id,)
            ).fetchone()
            db.commit()
        return dict(row)

    def add_determination(self, item: DeadlineDetermination) -> dict[str, Any]:
        obligation_id = self._required(item.obligation_record_id, "obligation_record_id", 200)
        trigger_date = self._date(item.trigger_date, "trigger_date")
        due_date = self._date(item.due_date, "due_date")
        method = self._required(item.calculation_method, "calculation_method", 500)
        basis = self._required(item.calculation_basis, "calculation_basis", 4000)
        reviewer = self._required(item.reviewed_by, "reviewed_by", 500)
        reviewed_at = self._reviewed_at(item.reviewed_at)
        excerpt = self._required(item.source_excerpt, "source_excerpt", 20000)
        source = self.archive.get(item.source_archive_id)
        if source is None:
            raise LookupError("determination source archive document does not exist")
        if source["rights_status"] != "permitted":
            raise PermissionError("determination source rights must be permitted")
        excerpt_hash = hashlib.sha256(excerpt.encode("utf-8")).hexdigest()
        now = datetime.now(timezone.utc).isoformat()
        determination_id = str(uuid4())
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            obligation = db.execute(
                "SELECT jurisdiction_id FROM legal_obligations WHERE record_id=?",
                (obligation_id,),
            ).fetchone()
            if obligation is None:
                db.rollback()
                raise LookupError("obligation record does not exist")
            if source["jurisdiction_id"] != obligation["jurisdiction_id"]:
                db.rollback()
                raise ValueError("determination source jurisdiction mismatch")
            db.execute("""
                INSERT INTO legal_deadline_determinations (
                    determination_id, obligation_record_id, trigger_date, due_date,
                    calculation_method, calculation_basis, reviewed_by, reviewed_at,
                    source_archive_id, source_sha256, source_excerpt, excerpt_sha256,
                    notes, recorded_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                determination_id, obligation_id, trigger_date, due_date, method, basis,
                reviewer, reviewed_at, item.source_archive_id, source["content_sha256"],
                excerpt, excerpt_hash, item.notes, now,
            ))
            row = db.execute(
                "SELECT * FROM legal_deadline_determinations WHERE determination_id=?",
                (determination_id,),
            ).fetchone()
            db.commit()
        return dict(row)

    def add_event(self, item: DeadlineEvent) -> dict[str, Any]:
        determination_id = self._required(item.determination_id, "determination_id", 200)
        event_type = self._required(item.event_type, "event_type", 100)
        if event_type not in self._EVENT_TYPES:
            raise ValueError("unsupported deadline event_type")
        event_date = self._date(item.event_date, "event_date")
        resulting_due = (
            self._date(item.resulting_due_date, "resulting_due_date")
            if item.resulting_due_date else None
        )
        explanation = self._required(item.explanation, "explanation", 4000)
        excerpt = self._required(item.source_excerpt, "source_excerpt", 20000)
        reviewer = self._required(item.reviewed_by, "reviewed_by", 500)
        reviewed_at = self._reviewed_at(item.reviewed_at)
        source = self.archive.get(item.source_archive_id)
        if source is None:
            raise LookupError("event source archive document does not exist")
        if source["rights_status"] != "permitted":
            raise PermissionError("event source archive rights must be permitted")
        excerpt_hash = hashlib.sha256(excerpt.encode("utf-8")).hexdigest()
        now = datetime.now(timezone.utc).isoformat()
        event_id = str(uuid4())
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            determination = db.execute("""
                SELECT o.jurisdiction_id
                FROM legal_deadline_determinations d
                JOIN legal_obligations o ON o.record_id=d.obligation_record_id
                WHERE d.determination_id=?
            """, (determination_id,)).fetchone()
            if determination is None:
                db.rollback()
                raise LookupError("deadline determination does not exist")
            if source["jurisdiction_id"] != determination["jurisdiction_id"]:
                db.rollback()
                raise ValueError("event source jurisdiction mismatch")
            db.execute("""
                INSERT INTO legal_deadline_events (
                    event_id, determination_id, event_type, event_date,
                    resulting_due_date, explanation, source_archive_id, source_sha256,
                    source_excerpt, excerpt_sha256, reviewed_by, reviewed_at, recorded_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                event_id, determination_id, event_type, event_date, resulting_due,
                explanation, item.source_archive_id, source["content_sha256"], excerpt,
                excerpt_hash, reviewer, reviewed_at, now,
            ))
            row = db.execute(
                "SELECT * FROM legal_deadline_events WHERE event_id=?", (event_id,)
            ).fetchone()
            db.commit()
        return dict(row)

    def list_obligations(
        self, jurisdiction_id: str, act_id: str, provision_id: str | None = None
    ) -> list[dict[str, Any]]:
        with self._lock, self._connect() as db:
            if provision_id is None:
                rows = db.execute("""
                    SELECT * FROM legal_obligations
                    WHERE jurisdiction_id=? AND act_id=?
                    ORDER BY effective_from, provision_id, record_id
                """, (jurisdiction_id, act_id)).fetchall()
            else:
                rows = db.execute("""
                    SELECT * FROM legal_obligations
                    WHERE jurisdiction_id=? AND act_id=? AND provision_id=?
                    ORDER BY effective_from, record_id
                """, (jurisdiction_id, act_id, provision_id)).fetchall()
        return [dict(row) for row in rows]

    def list_determinations(self, obligation_record_id: str) -> list[dict[str, Any]]:
        with self._lock, self._connect() as db:
            rows = db.execute("""
                SELECT * FROM legal_deadline_determinations
                WHERE obligation_record_id=? ORDER BY trigger_date, due_date, determination_id
            """, (obligation_record_id,)).fetchall()
        return [dict(row) for row in rows]

    def list_events(self, determination_id: str) -> list[dict[str, Any]]:
        with self._lock, self._connect() as db:
            rows = db.execute("""
                SELECT * FROM legal_deadline_events
                WHERE determination_id=? ORDER BY event_date, event_id
            """, (determination_id,)).fetchall()
        return [dict(row) for row in rows]

    def verify_sources(self, jurisdiction_id: str, act_id: str) -> dict[str, Any]:
        findings: list[dict[str, str]] = []
        checked = 0
        with self._lock, self._connect() as db:
            obligations = db.execute("""
                SELECT record_id, source_archive_id, source_sha256
                FROM legal_obligations WHERE jurisdiction_id=? AND act_id=?
            """, (jurisdiction_id, act_id)).fetchall()
            determinations = db.execute("""
                SELECT d.determination_id, d.source_archive_id, d.source_sha256
                FROM legal_deadline_determinations d
                JOIN legal_obligations o ON o.record_id=d.obligation_record_id
                WHERE o.jurisdiction_id=? AND o.act_id=?
            """, (jurisdiction_id, act_id)).fetchall()
            events = db.execute("""
                SELECT e.event_id, e.source_archive_id, e.source_sha256
                FROM legal_deadline_events e
                JOIN legal_deadline_determinations d
                  ON d.determination_id=e.determination_id
                JOIN legal_obligations o ON o.record_id=d.obligation_record_id
                WHERE o.jurisdiction_id=? AND o.act_id=?
            """, (jurisdiction_id, act_id)).fetchall()
        for records, id_key in (
            (obligations, "record_id"),
            (determinations, "determination_id"),
            (events, "event_id"),
        ):
            for record in records:
                source = self.archive.get(record["source_archive_id"])
                if source is None or source["jurisdiction_id"] != jurisdiction_id:
                    findings.append({
                        "record_id": record[id_key],
                        "code": "SOURCE_MISSING_OR_WRONG_JURISDICTION",
                    })
                    continue
                if source["rights_status"] != "permitted":
                    findings.append({
                        "record_id": record[id_key],
                        "code": "SOURCE_RIGHTS_NOT_PERMITTED",
                    })
                    continue
                if source["content_sha256"] != record["source_sha256"]:
                    findings.append({
                        "record_id": record[id_key],
                        "code": "SOURCE_HASH_METADATA_MISMATCH",
                    })
                    continue
                try:
                    payload = self.archive.read_content(record["source_archive_id"])
                except (OSError, KeyError, ValueError):
                    findings.append({
                        "record_id": record[id_key],
                        "code": "SOURCE_READ_OR_INTEGRITY_FAILURE",
                    })
                    continue
                if hashlib.sha256(payload).hexdigest() != record["source_sha256"]:
                    findings.append({
                        "record_id": record[id_key],
                        "code": "SOURCE_HASH_MISMATCH",
                    })
                    continue
                checked += 1
        total = len(obligations) + len(determinations) + len(events)
        return {
            "obligation_count": len(obligations),
            "determination_count": len(determinations),
            "event_count": len(events),
            "source_records_checked": checked,
            "finding_count": len(findings),
            "findings": findings,
            "source_integrity_verified": total > 0 and checked == total and not findings,
            "deadline_calculation_verified": False,
            "legal_effect_verified": False,
            "compliance_status_verified": False,
        }

    def status(self) -> dict[str, Any]:
        with self._lock, self._connect() as db:
            row = db.execute("""
                SELECT
                    (SELECT COUNT(*) FROM legal_obligations) AS obligation_count,
                    (SELECT COUNT(*) FROM legal_deadline_determinations) AS determination_count,
                    (SELECT COUNT(*) FROM legal_deadline_events) AS event_count
            """).fetchone()
        return {
            "obligation_count": row["obligation_count"],
            "determination_count": row["determination_count"],
            "event_count": row["event_count"],
            "deadline_calculation_verified": False,
            "legal_effect_verified": False,
            "coverage_complete": False,
        }
