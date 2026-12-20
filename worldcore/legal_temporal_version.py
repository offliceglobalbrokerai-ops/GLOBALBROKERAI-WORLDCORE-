"""Append-only temporal register for legal text versions.

Dates are ISO calendar dates. Effective intervals use [effective_from, effective_until):
the start is inclusive and the end is exclusive. This module records temporal metadata and
archive references; it does not reconstruct consolidated legal text or decide legal effect.
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from threading import RLock
from typing import Any, Literal
from uuid import uuid4

from .legal_raw_archive import LegalRawArchive

VersionKind = Literal["enactment", "amendment", "consolidation", "repeal", "correction"]
_VERSION_KINDS = {"enactment", "amendment", "consolidation", "repeal", "correction"}
_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,199}$")


@dataclass(frozen=True)
class LegalTextVersion:
    jurisdiction_id: str
    act_id: str
    version_id: str
    scope_id: str
    archive_id: str
    published_on: str
    effective_from: str
    effective_until: str | None = None
    kind: VersionKind = "enactment"
    amendment_act_id: str | None = None
    source_reference: str | None = None
    notes: str | None = None


@dataclass(frozen=True)
class AmendmentRelation:
    jurisdiction_id: str
    amending_act_id: str
    amended_act_id: str
    relation_type: str
    published_on: str
    effective_from: str
    source_archive_id: str
    target_scope_id: str = "ACT"
    target_version_id: str | None = None
    provision_reference: str | None = None


class LegalTemporalVersionEngine:
    """Stores immutable legal-version metadata and explicit amendment relations."""

    def __init__(
        self,
        archive: LegalRawArchive,
        database_path: str | Path = "data/worldcore.db",
    ) -> None:
        self.archive = archive
        self.database_path = str(database_path)
        self._lock = RLock()
        self._memory_connection: sqlite3.Connection | None = None
        if self.database_path == ":memory:":
            self._memory_connection = sqlite3.connect(":memory:", timeout=30)
            self._memory_connection.row_factory = sqlite3.Row
        else:
            Path(self.database_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        with self._lock, self._connect() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS legal_text_versions (
                    record_id TEXT PRIMARY KEY,
                    jurisdiction_id TEXT NOT NULL,
                    act_id TEXT NOT NULL,
                    version_id TEXT NOT NULL,
                    scope_id TEXT NOT NULL,
                    archive_id TEXT NOT NULL,
                    text_sha256 TEXT NOT NULL,
                    published_on TEXT NOT NULL,
                    effective_from TEXT NOT NULL,
                    effective_until TEXT,
                    kind TEXT NOT NULL,
                    amendment_act_id TEXT,
                    source_reference TEXT,
                    notes TEXT,
                    recorded_at TEXT NOT NULL,
                    UNIQUE(jurisdiction_id, act_id, version_id, scope_id),
                    CHECK(effective_until IS NULL OR effective_until > effective_from)
                )
            """)
            db.execute("""
                CREATE INDEX IF NOT EXISTS idx_legal_versions_timeline
                ON legal_text_versions(jurisdiction_id, act_id, scope_id, effective_from)
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS legal_amendment_relations (
                    relation_id TEXT PRIMARY KEY,
                    jurisdiction_id TEXT NOT NULL,
                    amending_act_id TEXT NOT NULL,
                    amended_act_id TEXT NOT NULL,
                    relation_type TEXT NOT NULL,
                    published_on TEXT NOT NULL,
                    effective_from TEXT NOT NULL,
                    source_archive_id TEXT NOT NULL,
                    target_scope_id TEXT NOT NULL,
                    target_version_id TEXT,
                    provision_reference TEXT,
                    recorded_at TEXT NOT NULL,
                    UNIQUE(jurisdiction_id, amending_act_id, amended_act_id,
                           relation_type, target_scope_id, effective_from,
                           provision_reference)
                )
            """)
            db.execute("""
                CREATE INDEX IF NOT EXISTS idx_legal_amendment_target
                ON legal_amendment_relations(jurisdiction_id, amended_act_id, effective_from)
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
            raise ValueError(f"{field} must be an ISO date YYYY-MM-DD")
        try:
            parsed = date.fromisoformat(value)
        except ValueError as exc:
            raise ValueError(f"{field} must be an ISO date YYYY-MM-DD") from exc
        if parsed.isoformat() != value:
            raise ValueError(f"{field} must use canonical YYYY-MM-DD format")
        return value

    @staticmethod
    def _identifier(value: str, field: str) -> str:
        if not isinstance(value, str) or not _ID.fullmatch(value):
            raise ValueError(f"{field} must be a valid identifier (1..200 characters)")
        return value

    def _archive_record(self, archive_id: str, jurisdiction_id: str) -> dict[str, Any]:
        record = self.archive.get(archive_id)
        if record is None:
            raise LookupError("referenced raw archive document does not exist")
        if record["jurisdiction_id"] != jurisdiction_id:
            raise ValueError("archive document jurisdiction does not match legal version")
        if record["rights_status"] != "permitted":
            raise PermissionError("legal temporal version requires permitted archive rights")
        return record

    def add_version(self, version: LegalTextVersion) -> dict[str, Any]:
        jurisdiction = self._identifier(version.jurisdiction_id, "jurisdiction_id")
        act = self._identifier(version.act_id, "act_id")
        version_id = self._identifier(version.version_id, "version_id")
        scope = self._identifier(version.scope_id, "scope_id")
        published = self._date(version.published_on, "published_on")
        start = self._date(version.effective_from, "effective_from")
        end = self._date(version.effective_until, "effective_until") if version.effective_until else None
        if end is not None and end <= start:
            raise ValueError("effective_until must be later than effective_from")
        if version.kind not in _VERSION_KINDS:
            raise ValueError("unsupported legal version kind")
        if version.kind == "amendment" and not version.amendment_act_id:
            raise ValueError("amendment versions require amendment_act_id")
        if version.amendment_act_id:
            self._identifier(version.amendment_act_id, "amendment_act_id")
        if version.source_reference is not None and len(version.source_reference) > 2000:
            raise ValueError("source_reference is too long")
        if version.notes is not None and len(version.notes) > 4000:
            raise ValueError("notes is too long")
        archive_record = self._archive_record(version.archive_id, jurisdiction)
        digest = archive_record["content_sha256"]
        now = datetime.now(timezone.utc).isoformat()
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            duplicate = db.execute("""
                SELECT * FROM legal_text_versions
                WHERE jurisdiction_id=? AND act_id=? AND version_id=? AND scope_id=?
            """, (jurisdiction, act, version_id, scope)).fetchone()
            if duplicate is not None:
                if duplicate["archive_id"] == version.archive_id:
                    db.commit()
                    return self._decode_version(duplicate)
                db.rollback()
                raise ValueError("version identifier already exists with different source archive")
            overlaps = db.execute("""
                SELECT version_id, effective_from, effective_until
                FROM legal_text_versions
                WHERE jurisdiction_id=? AND act_id=? AND scope_id=?
                  AND (? IS NULL OR effective_from < ?)
                  AND (effective_until IS NULL OR effective_until > ?)
                LIMIT 1
            """, (jurisdiction, act, scope, end, end, start)).fetchone()
            if overlaps is not None:
                db.rollback()
                raise ValueError(
                    "effective interval overlaps existing version "
                    + str(overlaps["version_id"])
                )
            record_id = str(uuid4())
            db.execute("""
                INSERT INTO legal_text_versions (
                    record_id, jurisdiction_id, act_id, version_id, scope_id, archive_id,
                    text_sha256, published_on, effective_from, effective_until, kind,
                    amendment_act_id, source_reference, notes, recorded_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                record_id, jurisdiction, act, version_id, scope, version.archive_id,
                digest, published, start, end, version.kind, version.amendment_act_id,
                version.source_reference, version.notes, now,
            ))
            row = db.execute(
                "SELECT * FROM legal_text_versions WHERE record_id=?", (record_id,)
            ).fetchone()
            db.commit()
        return self._decode_version(row)

    @staticmethod
    def _decode_version(row: sqlite3.Row) -> dict[str, Any]:
        result = dict(row)
        result["temporal_status"] = "metadata_recorded_content_not_legally_verified"
        return result

    def get_version(
        self, jurisdiction_id: str, act_id: str, version_id: str, scope_id: str = "ACT"
    ) -> dict[str, Any] | None:
        with self._lock, self._connect() as db:
            row = db.execute("""
                SELECT * FROM legal_text_versions
                WHERE jurisdiction_id=? AND act_id=? AND version_id=? AND scope_id=?
            """, (jurisdiction_id, act_id, version_id, scope_id)).fetchone()
        return self._decode_version(row) if row else None

    def version_at(
        self, jurisdiction_id: str, act_id: str, on_date: str, scope_id: str = "ACT"
    ) -> dict[str, Any] | None:
        day = self._date(on_date, "on_date")
        with self._lock, self._connect() as db:
            rows = db.execute("""
                SELECT * FROM legal_text_versions
                WHERE jurisdiction_id=? AND act_id=? AND scope_id=?
                  AND effective_from <= ?
                  AND (effective_until IS NULL OR ? < effective_until)
                ORDER BY effective_from DESC
            """, (jurisdiction_id, act_id, scope_id, day, day)).fetchall()
        if len(rows) > 1:
            raise RuntimeError("temporal integrity failure: multiple versions effective on date")
        return self._decode_version(rows[0]) if rows else None

    def list_versions(
        self, jurisdiction_id: str, act_id: str, scope_id: str = "ACT"
    ) -> list[dict[str, Any]]:
        with self._lock, self._connect() as db:
            rows = db.execute("""
                SELECT * FROM legal_text_versions
                WHERE jurisdiction_id=? AND act_id=? AND scope_id=?
                ORDER BY effective_from, version_id
            """, (jurisdiction_id, act_id, scope_id)).fetchall()
        return [self._decode_version(row) for row in rows]

    def add_amendment_relation(self, relation: AmendmentRelation) -> dict[str, Any]:
        jurisdiction = self._identifier(relation.jurisdiction_id, "jurisdiction_id")
        amending = self._identifier(relation.amending_act_id, "amending_act_id")
        amended = self._identifier(relation.amended_act_id, "amended_act_id")
        scope = self._identifier(relation.target_scope_id, "target_scope_id")
        if amending == amended:
            raise ValueError("an act cannot amend itself")
        if not isinstance(relation.relation_type, str) or not relation.relation_type.strip():
            raise ValueError("relation_type is required")
        if len(relation.relation_type) > 100:
            raise ValueError("relation_type is too long")
        published = self._date(relation.published_on, "published_on")
        effective = self._date(relation.effective_from, "effective_from")
        if relation.target_version_id:
            self._identifier(relation.target_version_id, "target_version_id")
        archive_record = self._archive_record(relation.source_archive_id, jurisdiction)
        now = datetime.now(timezone.utc).isoformat()
        relation_id = str(uuid4())
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("""
                INSERT INTO legal_amendment_relations (
                    relation_id, jurisdiction_id, amending_act_id, amended_act_id,
                    relation_type, published_on, effective_from, source_archive_id,
                    target_scope_id, target_version_id, provision_reference, recorded_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                relation_id, jurisdiction, amending, amended, relation.relation_type.strip(),
                published, effective, relation.source_archive_id, scope,
                relation.target_version_id, relation.provision_reference, now,
            ))
            row = db.execute(
                "SELECT * FROM legal_amendment_relations WHERE relation_id=?",
                (relation_id,),
            ).fetchone()
            db.commit()
        return dict(row)

    def list_amendments(
        self, jurisdiction_id: str, amended_act_id: str
    ) -> list[dict[str, Any]]:
        with self._lock, self._connect() as db:
            rows = db.execute("""
                SELECT * FROM legal_amendment_relations
                WHERE jurisdiction_id=? AND amended_act_id=?
                ORDER BY effective_from, amending_act_id
            """, (jurisdiction_id, amended_act_id)).fetchall()
        return [dict(row) for row in rows]

    def coverage_status(self) -> dict[str, Any]:
        with self._lock, self._connect() as db:
            versions = db.execute(
                "SELECT COUNT(*) AS n FROM legal_text_versions"
            ).fetchone()["n"]
            acts = db.execute("""
                SELECT COUNT(DISTINCT jurisdiction_id || ':' || act_id) AS n
                FROM legal_text_versions
            """).fetchone()["n"]
            relations = db.execute(
                "SELECT COUNT(*) AS n FROM legal_amendment_relations"
            ).fetchone()["n"]
        return {
            "version_record_count": versions,
            "act_count": acts,
            "amendment_relation_count": relations,
            "temporal_metadata_verified": False,
            "consolidated_text_generated": False,
        }
