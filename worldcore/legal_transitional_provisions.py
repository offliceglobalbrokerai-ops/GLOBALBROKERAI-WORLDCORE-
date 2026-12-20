"""Evidence-linked register of transitional and savings provisions.

Records supplied and reviewed by a human; this module does not interpret legal effects,
decide which persons qualify, or infer deadlines from statutory wording.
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
class TransitionalProvision:
    jurisdiction_id: str
    act_id: str
    provision_id: str
    transition_type: str
    text_excerpt: str
    applies_to: str
    effective_from: str
    effective_until: str | None
    source_archive_id: str
    extraction_method: str
    reviewed_by: str
    reviewed_at: str
    related_act_id: str | None = None
    relation_id: str | None = None
    notes: str | None = None


class LegalTransitionalProvisionEngine:
    """Append-only register for sourced transitional-provision metadata."""

    _TRANSITION_TYPES = {
        "pending_proceedings", "existing_rights", "existing_obligations",
        "deadlines", "licenses_and_permits", "contracts", "employment",
        "tax", "administrative_process", "institutional_transfer",
        "repeal_savings", "other",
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
                CREATE TABLE IF NOT EXISTS legal_transitional_provisions (
                    record_id TEXT PRIMARY KEY,
                    jurisdiction_id TEXT NOT NULL,
                    act_id TEXT NOT NULL,
                    provision_id TEXT NOT NULL,
                    transition_type TEXT NOT NULL,
                    text_excerpt TEXT NOT NULL,
                    excerpt_sha256 TEXT NOT NULL,
                    applies_to TEXT NOT NULL,
                    effective_from TEXT NOT NULL,
                    effective_until TEXT,
                    source_archive_id TEXT NOT NULL,
                    source_sha256 TEXT NOT NULL,
                    extraction_method TEXT NOT NULL,
                    reviewed_by TEXT NOT NULL,
                    reviewed_at TEXT NOT NULL,
                    related_act_id TEXT,
                    relation_id TEXT,
                    notes TEXT,
                    recorded_at TEXT NOT NULL,
                    UNIQUE(jurisdiction_id, act_id, provision_id, source_archive_id,
                           excerpt_sha256, effective_from),
                    CHECK(effective_until IS NULL OR effective_until > effective_from)
                )
            """)
            db.execute("""
                CREATE INDEX IF NOT EXISTS idx_legal_transition_timeline
                ON legal_transitional_provisions(
                    jurisdiction_id, act_id, effective_from, provision_id
                )
            """)

    def _connect(self) -> sqlite3.Connection:
        if self._memory_connection is not None:
            return self._memory_connection
        db = sqlite3.connect(self.database_path, timeout=30)
        db.row_factory = sqlite3.Row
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
    def _required(value: str, field: str, limit: int = 1000) -> str:
        if not isinstance(value, str) or not value.strip() or len(value) > limit:
            raise ValueError(f"{field} must contain 1..{limit} characters")
        return value.strip()

    def add(self, item: TransitionalProvision) -> dict[str, Any]:
        jurisdiction = self._required(item.jurisdiction_id, "jurisdiction_id", 200)
        act = self._required(item.act_id, "act_id", 200)
        provision = self._required(item.provision_id, "provision_id", 200)
        transition_type = self._required(item.transition_type, "transition_type", 100)
        if transition_type not in self._TRANSITION_TYPES:
            raise ValueError("unsupported transition_type")
        excerpt = self._required(item.text_excerpt, "text_excerpt", 20000)
        applies_to = self._required(item.applies_to, "applies_to", 4000)
        start = self._date(item.effective_from, "effective_from")
        end = self._date(item.effective_until, "effective_until") if item.effective_until else None
        if end is not None and end <= start:
            raise ValueError("effective_until must be later than effective_from")
        method = self._required(item.extraction_method, "extraction_method", 500)
        reviewer = self._required(item.reviewed_by, "reviewed_by", 500)
        if not isinstance(item.reviewed_at, str):
            raise ValueError("reviewed_at must be timezone-aware ISO-8601")
        try:
            reviewed = datetime.fromisoformat(item.reviewed_at.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("reviewed_at must be timezone-aware ISO-8601") from exc
        if reviewed.tzinfo is None or reviewed > datetime.now(timezone.utc):
            raise ValueError("reviewed_at must be past or present and timezone-aware")
        related_act = (
            self._required(item.related_act_id, "related_act_id", 200)
            if item.related_act_id is not None else None
        )
        relation_id = (
            self._required(item.relation_id, "relation_id", 200)
            if item.relation_id is not None else None
        )
        notes = item.notes
        if notes is not None and (not isinstance(notes, str) or len(notes) > 4000):
            raise ValueError("notes must be at most 4000 characters")

        source = self.archive.get(item.source_archive_id)
        if source is None:
            raise LookupError("source archive document does not exist")
        if source["jurisdiction_id"] != jurisdiction:
            raise ValueError("source archive jurisdiction mismatch")
        if source["rights_status"] != "permitted":
            raise PermissionError("source archive rights must be permitted")

        excerpt_hash = hashlib.sha256(excerpt.encode("utf-8")).hexdigest()
        now = datetime.now(timezone.utc).isoformat()
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            overlap = db.execute("""
                SELECT record_id FROM legal_transitional_provisions
                WHERE jurisdiction_id=? AND act_id=? AND provision_id=?
                  AND (? IS NULL OR effective_from < ?)
                  AND (effective_until IS NULL OR effective_until > ?)
                LIMIT 1
            """, (jurisdiction, act, provision, end, end, start)).fetchone()
            if overlap:
                db.rollback()
                raise ValueError("transitional provision interval overlaps an existing record")
            record_id = str(uuid4())
            db.execute("""
                INSERT INTO legal_transitional_provisions (
                    record_id, jurisdiction_id, act_id, provision_id, transition_type,
                    text_excerpt, excerpt_sha256, applies_to, effective_from, effective_until,
                    source_archive_id, source_sha256, extraction_method, reviewed_by,
                    reviewed_at, related_act_id, relation_id, notes, recorded_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                record_id, jurisdiction, act, provision, transition_type, excerpt,
                excerpt_hash, applies_to, start, end, item.source_archive_id,
                source["content_sha256"], method, reviewer,
                reviewed.astimezone(timezone.utc).isoformat(), related_act, relation_id,
                notes, now,
            ))
            row = db.execute(
                "SELECT * FROM legal_transitional_provisions WHERE record_id=?",
                (record_id,),
            ).fetchone()
            db.commit()
        return dict(row)

    def list_for_act(
        self, jurisdiction_id: str, act_id: str
    ) -> list[dict[str, Any]]:
        with self._lock, self._connect() as db:
            rows = db.execute("""
                SELECT * FROM legal_transitional_provisions
                WHERE jurisdiction_id=? AND act_id=?
                ORDER BY effective_from, provision_id, record_id
            """, (jurisdiction_id, act_id)).fetchall()
        return [dict(row) for row in rows]

    def effective_on(
        self, jurisdiction_id: str, act_id: str, on_date: str
    ) -> list[dict[str, Any]]:
        day = self._date(on_date, "on_date")
        with self._lock, self._connect() as db:
            rows = db.execute("""
                SELECT * FROM legal_transitional_provisions
                WHERE jurisdiction_id=? AND act_id=?
                  AND effective_from <= ?
                  AND (effective_until IS NULL OR ? < effective_until)
                ORDER BY provision_id, record_id
            """, (jurisdiction_id, act_id, day, day)).fetchall()
        return [dict(row) for row in rows]

    def verify_source_links(self, jurisdiction_id: str, act_id: str) -> dict[str, Any]:
        records = self.list_for_act(jurisdiction_id, act_id)
        findings = []
        verified = 0
        for record in records:
            source = self.archive.get(record["source_archive_id"])
            if source is None:
                findings.append({"record_id": record["record_id"], "code": "SOURCE_MISSING"})
                continue
            if source["jurisdiction_id"] != jurisdiction_id:
                findings.append({
                    "record_id": record["record_id"],
                    "code": "SOURCE_JURISDICTION_MISMATCH",
                })
                continue
            if source["rights_status"] != "permitted":
                findings.append({
                    "record_id": record["record_id"],
                    "code": "SOURCE_RIGHTS_NOT_PERMITTED",
                })
                continue
            if source["content_sha256"] != record["source_sha256"]:
                findings.append({
                    "record_id": record["record_id"],
                    "code": "SOURCE_HASH_METADATA_MISMATCH",
                })
                continue
            try:
                payload = self.archive.read_content(record["source_archive_id"])
            except (OSError, KeyError, ValueError):
                findings.append({
                    "record_id": record["record_id"],
                    "code": "SOURCE_READ_OR_INTEGRITY_FAILURE",
                })
                continue
            if hashlib.sha256(payload).hexdigest() != record["source_sha256"]:
                findings.append({"record_id": record["record_id"], "code": "SOURCE_HASH_MISMATCH"})
                continue
            verified += 1
        return {
            "record_count": len(records),
            "source_records_verified": verified,
            "finding_count": len(findings),
            "findings": findings,
            "source_integrity_verified": (
                bool(records) and not findings and verified == len(records)
            ),
            "transition_interpretation_verified": False,
            "legal_effect_verified": False,
        }

    def status(self) -> dict[str, Any]:
        with self._lock, self._connect() as db:
            row = db.execute("""
                SELECT COUNT(*) AS record_count,
                       COUNT(DISTINCT jurisdiction_id || ':' || act_id) AS act_count
                FROM legal_transitional_provisions
            """).fetchone()
        return {
            "record_count": row["record_count"],
            "act_count": row["act_count"],
            "transition_interpretation_verified": False,
            "legal_effect_verified": False,
            "coverage_complete": False,
        }
