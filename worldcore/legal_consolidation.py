"""Evidence-linked provision snapshots for date-specific legal text assembly.

This is a controlled assembly layer, not an automatic amendment interpreter. Text must be
submitted with a human review record and a permitted archived source. The output explicitly
does not claim full-act completeness or legal certification.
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
class ProvisionSnapshot:
    jurisdiction_id: str
    act_id: str
    provision_id: str
    text: str
    effective_from: str
    effective_until: str | None
    source_archive_id: str
    source_excerpt: str
    extraction_method: str
    reviewed_by: str
    reviewed_at: str


class LegalConsolidationEngine:
    """Stores reviewed provision snapshots and assembles those effective on a date."""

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
                CREATE TABLE IF NOT EXISTS legal_provision_snapshots (
                    snapshot_id TEXT PRIMARY KEY,
                    jurisdiction_id TEXT NOT NULL,
                    act_id TEXT NOT NULL,
                    provision_id TEXT NOT NULL,
                    text TEXT NOT NULL,
                    text_sha256 TEXT NOT NULL,
                    effective_from TEXT NOT NULL,
                    effective_until TEXT,
                    source_archive_id TEXT NOT NULL,
                    source_sha256 TEXT NOT NULL,
                    source_excerpt TEXT NOT NULL,
                    extraction_method TEXT NOT NULL,
                    reviewed_by TEXT NOT NULL,
                    reviewed_at TEXT NOT NULL,
                    recorded_at TEXT NOT NULL,
                    UNIQUE(jurisdiction_id, act_id, provision_id, effective_from,
                           source_archive_id, text_sha256),
                    CHECK(effective_until IS NULL OR effective_until > effective_from)
                )
            """)
            db.execute("""
                CREATE INDEX IF NOT EXISTS idx_legal_provision_timeline
                ON legal_provision_snapshots(jurisdiction_id, act_id, provision_id, effective_from)
            """)

    def _connect(self):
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

    def add_snapshot(self, item: ProvisionSnapshot) -> dict[str, Any]:
        jurisdiction = self._required(item.jurisdiction_id, "jurisdiction_id", 200)
        act = self._required(item.act_id, "act_id", 200)
        provision = self._required(item.provision_id, "provision_id", 200)
        if not isinstance(item.text, str) or not item.text.strip() or len(item.text) > 2_000_000:
            raise ValueError("text must contain 1..2,000,000 characters")
        start = self._date(item.effective_from, "effective_from")
        end = self._date(item.effective_until, "effective_until") if item.effective_until else None
        if end and end <= start:
            raise ValueError("effective_until must be later than effective_from")
        excerpt = self._required(item.source_excerpt, "source_excerpt", 10000)
        method = self._required(item.extraction_method, "extraction_method", 500)
        reviewer = self._required(item.reviewed_by, "reviewed_by", 500)
        if not isinstance(item.reviewed_at, str):
            raise ValueError("reviewed_at must be timezone-aware ISO-8601")
        try:
            reviewed = datetime.fromisoformat(item.reviewed_at.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("reviewed_at must be timezone-aware ISO-8601") from exc
        if reviewed.tzinfo is None or reviewed > datetime.now(timezone.utc):
            raise ValueError("reviewed_at must be a past or present timezone-aware timestamp")
        evidence = self.archive.get(item.source_archive_id)
        if evidence is None:
            raise LookupError("source archive document does not exist")
        if evidence["jurisdiction_id"] != jurisdiction:
            raise ValueError("source archive jurisdiction mismatch")
        if evidence["rights_status"] != "permitted":
            raise PermissionError("source archive rights must be permitted")

        digest = hashlib.sha256(item.text.encode("utf-8")).hexdigest()
        now = datetime.now(timezone.utc).isoformat()
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            overlap = db.execute("""
                SELECT snapshot_id FROM legal_provision_snapshots
                WHERE jurisdiction_id=? AND act_id=? AND provision_id=?
                  AND (? IS NULL OR effective_from < ?)
                  AND (effective_until IS NULL OR effective_until > ?)
                LIMIT 1
            """, (jurisdiction, act, provision, end, end, start)).fetchone()
            if overlap:
                db.rollback()
                raise ValueError("provision effective interval overlaps an existing snapshot")
            snapshot_id = str(uuid4())
            db.execute("""
                INSERT INTO legal_provision_snapshots (
                    snapshot_id, jurisdiction_id, act_id, provision_id, text, text_sha256,
                    effective_from, effective_until, source_archive_id, source_sha256,
                    source_excerpt, extraction_method, reviewed_by, reviewed_at, recorded_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (snapshot_id, jurisdiction, act, provision, item.text, digest, start, end,
                  item.source_archive_id, evidence["content_sha256"], excerpt, method,
                  reviewer, reviewed.astimezone(timezone.utc).isoformat(), now))
            row = db.execute(
                "SELECT * FROM legal_provision_snapshots WHERE snapshot_id=?", (snapshot_id,)
            ).fetchone()
            db.commit()
        return dict(row)

    def consolidate(
        self, jurisdiction_id: str, act_id: str, on_date: str
    ) -> dict[str, Any]:
        day = self._date(on_date, "on_date")
        with self._lock, self._connect() as db:
            rows = db.execute("""
                SELECT * FROM legal_provision_snapshots
                WHERE jurisdiction_id=? AND act_id=?
                  AND effective_from <= ?
                  AND (effective_until IS NULL OR ? < effective_until)
                ORDER BY provision_id
            """, (jurisdiction_id, act_id, day, day)).fetchall()
        provisions = [dict(row) for row in rows]
        return {
            "jurisdiction_id": jurisdiction_id,
            "act_id": act_id,
            "as_of_date": day,
            "provision_count": len(provisions),
            "provisions": provisions,
            "assembly_status": "assembled_from_reviewed_provision_snapshots",
            "full_act_completeness_verified": False,
            "legal_effect_certified": False,
        }

    def list_snapshots(
        self, jurisdiction_id: str, act_id: str, provision_id: str
    ) -> list[dict[str, Any]]:
        with self._lock, self._connect() as db:
            rows = db.execute("""
                SELECT * FROM legal_provision_snapshots
                WHERE jurisdiction_id=? AND act_id=? AND provision_id=?
                ORDER BY effective_from, snapshot_id
            """, (jurisdiction_id, act_id, provision_id)).fetchall()
        return [dict(row) for row in rows]

    def list_act_snapshots(
        self, jurisdiction_id: str, act_id: str
    ) -> list[dict[str, Any]]:
        """List every provision snapshot for an act, including unanticipated provisions."""
        with self._lock, self._connect() as db:
            rows = db.execute("""
                SELECT * FROM legal_provision_snapshots
                WHERE jurisdiction_id=? AND act_id=?
                ORDER BY provision_id, effective_from, snapshot_id
            """, (jurisdiction_id, act_id)).fetchall()
        return [dict(row) for row in rows]

    def consolidation_status(self) -> dict[str, Any]:
        with self._lock, self._connect() as db:
            row = db.execute("""
                SELECT COUNT(*) AS snapshot_count,
                       COUNT(DISTINCT jurisdiction_id || ':' || act_id) AS act_count,
                       COUNT(DISTINCT provision_id) AS provision_id_count
                FROM legal_provision_snapshots
            """).fetchone()
        return {
            "snapshot_count": row["snapshot_count"],
            "act_count": row["act_count"],
            "provision_id_count": row["provision_id_count"],
            "full_act_completeness_verified": False,
            "legal_effect_certified": False,
        }
