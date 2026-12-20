"""Evidence-linked case-law register; it does not infer precedential force or legal effect."""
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
class CourtDecision:
    jurisdiction_id: str
    court_id: str
    court_name: str
    decision_id: str
    docket_number: str
    decision_date: str
    title: str
    archive_id: str
    source_excerpt: str
    reviewed_by: str
    reviewed_at: str
    chamber: str | None = None
    decision_type: str | None = None
    outcome: str | None = None
    publication_status: str = "unknown"
    external_url: str | None = None
    language: str | None = None


@dataclass(frozen=True)
class DecisionComponent:
    decision_record_id: str
    component_type: str
    text: str
    archive_id: str
    source_excerpt: str
    reviewed_by: str
    reviewed_at: str
    provision_node_id: str | None = None
    paragraph_reference: str | None = None
    start_offset: int | None = None
    end_offset: int | None = None


@dataclass(frozen=True)
class DecisionRelation:
    jurisdiction_id: str
    source_decision_id: str
    target_decision_id: str
    relation_type: str
    archive_id: str
    source_excerpt: str
    reviewed_by: str
    reviewed_at: str
    relation_date: str | None = None
    notes: str | None = None


class LegalCaseLawIntelligence:
    """Stores court decisions, sourced text components and reviewed decision relations."""

    _COMPONENTS = {
        "headnote", "legal_holding", "reasoning", "facts",
        "procedural_history", "operative_part", "dissent", "concurrence",
        "separate_opinion", "other",
    }
    _RELATIONS = {
        "follows", "distinguishes", "overrules", "confirms",
        "reverses", "annuls", "refers_to", "applies", "other",
    }
    _PUBLICATION = {"published", "unpublished", "partially_published", "unknown"}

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
            self._memory_connection.execute("PRAGMA foreign_keys=ON")
        else:
            Path(self.database_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        with self._lock, self._connect() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS legal_case_decisions (
                    record_id TEXT PRIMARY KEY,
                    jurisdiction_id TEXT NOT NULL,
                    court_id TEXT NOT NULL,
                    court_name TEXT NOT NULL,
                    decision_id TEXT NOT NULL,
                    docket_number TEXT NOT NULL,
                    decision_date TEXT NOT NULL,
                    title TEXT NOT NULL,
                    chamber TEXT,
                    decision_type TEXT,
                    outcome TEXT,
                    publication_status TEXT NOT NULL,
                    external_url TEXT,
                    language TEXT,
                    archive_id TEXT NOT NULL,
                    source_sha256 TEXT NOT NULL,
                    source_excerpt TEXT NOT NULL,
                    excerpt_sha256 TEXT NOT NULL,
                    reviewed_by TEXT NOT NULL,
                    reviewed_at TEXT NOT NULL,
                    recorded_at TEXT NOT NULL,
                    UNIQUE(jurisdiction_id, court_id, decision_id),
                    UNIQUE(jurisdiction_id, court_id, docket_number, decision_date)
                )
            """)
            db.execute("""
                CREATE INDEX IF NOT EXISTS idx_case_decision_date
                ON legal_case_decisions(jurisdiction_id, court_id, decision_date)
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS legal_case_decision_components (
                    component_id TEXT PRIMARY KEY,
                    decision_record_id TEXT NOT NULL,
                    component_type TEXT NOT NULL,
                    text_content TEXT NOT NULL,
                    text_sha256 TEXT NOT NULL,
                    archive_id TEXT NOT NULL,
                    source_sha256 TEXT NOT NULL,
                    source_excerpt TEXT NOT NULL,
                    excerpt_sha256 TEXT NOT NULL,
                    provision_node_id TEXT,
                    paragraph_reference TEXT,
                    start_offset INTEGER,
                    end_offset INTEGER,
                    reviewed_by TEXT NOT NULL,
                    reviewed_at TEXT NOT NULL,
                    recorded_at TEXT NOT NULL,
                    UNIQUE(decision_record_id, component_type, text_sha256),
                    FOREIGN KEY(decision_record_id)
                        REFERENCES legal_case_decisions(record_id)
                )
            """)
            db.execute("""
                CREATE INDEX IF NOT EXISTS idx_case_components_decision
                ON legal_case_decision_components(decision_record_id, component_type)
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS legal_case_decision_relations (
                    relation_id TEXT PRIMARY KEY,
                    jurisdiction_id TEXT NOT NULL,
                    source_decision_id TEXT NOT NULL,
                    target_decision_id TEXT NOT NULL,
                    relation_type TEXT NOT NULL,
                    relation_date TEXT,
                    archive_id TEXT NOT NULL,
                    source_sha256 TEXT NOT NULL,
                    source_excerpt TEXT NOT NULL,
                    excerpt_sha256 TEXT NOT NULL,
                    reviewed_by TEXT NOT NULL,
                    reviewed_at TEXT NOT NULL,
                    notes TEXT,
                    recorded_at TEXT NOT NULL,
                    UNIQUE(jurisdiction_id, source_decision_id, target_decision_id,
                           relation_type, archive_id, excerpt_sha256),
                    CHECK(source_decision_id != target_decision_id)
                )
            """)
            db.execute("""
                CREATE INDEX IF NOT EXISTS idx_case_relations_source
                ON legal_case_decision_relations(jurisdiction_id, source_decision_id)
            """)

    def _connect(self) -> sqlite3.Connection:
        if self._memory_connection is not None:
            return self._memory_connection
        db = sqlite3.connect(self.database_path, timeout=30)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        return db

    @staticmethod
    def _required(value: str, field: str, limit: int = 2000) -> str:
        if not isinstance(value, str) or not value.strip() or len(value) > limit:
            raise ValueError(f"{field} must contain 1..{limit} characters")
        return value.strip()

    @staticmethod
    def _iso_date(value: str, field: str) -> str:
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
            raise LookupError("archive source does not exist")
        if source["jurisdiction_id"] != jurisdiction_id:
            raise ValueError("archive source jurisdiction mismatch")
        if source["rights_status"] != "permitted":
            raise PermissionError("archive source rights must be permitted")
        return source

    @staticmethod
    def _excerpt_in_source(excerpt: str, payload: bytes) -> bool:
        try:
            return excerpt.encode("utf-8") in payload
        except UnicodeEncodeError:
            return False

    def add_decision(self, item: CourtDecision) -> dict[str, Any]:
        jurisdiction = self._required(item.jurisdiction_id, "jurisdiction_id", 200)
        court_id = self._required(item.court_id, "court_id", 300)
        court_name = self._required(item.court_name, "court_name", 1000)
        decision_id = self._required(item.decision_id, "decision_id", 500)
        docket = self._required(item.docket_number, "docket_number", 500)
        decision_date = self._iso_date(item.decision_date, "decision_date")
        title = self._required(item.title, "title", 2000)
        excerpt = self._required(item.source_excerpt, "source_excerpt", 20000)
        reviewer = self._required(item.reviewed_by, "reviewed_by", 500)
        reviewed_at = self._reviewed_at(item.reviewed_at)
        if item.publication_status not in self._PUBLICATION:
            raise ValueError("unsupported publication_status")
        optional = {}
        for field in ("chamber", "decision_type", "outcome", "external_url", "language"):
            value = getattr(item, field)
            if value is not None:
                optional[field] = self._required(value, field, 2000)
            else:
                optional[field] = None
        source = self._source(item.archive_id, jurisdiction)
        payload = self.archive.read_content(item.archive_id)
        if not self._excerpt_in_source(excerpt, payload):
            raise ValueError("source_excerpt was not found in archived source bytes")
        excerpt_hash = hashlib.sha256(excerpt.encode("utf-8")).hexdigest()
        record_id = str(uuid4())
        now = datetime.now(timezone.utc).isoformat()
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute("""
                SELECT * FROM legal_case_decisions
                WHERE jurisdiction_id=? AND court_id=? AND decision_id=?
            """, (jurisdiction, court_id, decision_id)).fetchone()
            if existing is not None:
                db.commit()
                return dict(existing)
            db.execute("""
                INSERT INTO legal_case_decisions (
                    record_id, jurisdiction_id, court_id, court_name, decision_id,
                    docket_number, decision_date, title, chamber, decision_type,
                    outcome, publication_status, external_url, language, archive_id,
                    source_sha256, source_excerpt, excerpt_sha256, reviewed_by,
                    reviewed_at, recorded_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                record_id, jurisdiction, court_id, court_name, decision_id, docket,
                decision_date, title, optional["chamber"], optional["decision_type"],
                optional["outcome"], item.publication_status, optional["external_url"],
                optional["language"], item.archive_id, source["content_sha256"],
                excerpt, excerpt_hash, reviewer, reviewed_at, now,
            ))
            row = db.execute(
                "SELECT * FROM legal_case_decisions WHERE record_id=?", (record_id,)
            ).fetchone()
            db.commit()
        return dict(row)

    def add_component(self, item: DecisionComponent) -> dict[str, Any]:
        decision_id = self._required(item.decision_record_id, "decision_record_id", 200)
        component_type = self._required(item.component_type, "component_type", 100)
        if component_type not in self._COMPONENTS:
            raise ValueError("unsupported component_type")
        content = self._required(item.text, "text", 1000000)
        excerpt = self._required(item.source_excerpt, "source_excerpt", 20000)
        reviewer = self._required(item.reviewed_by, "reviewed_by", 500)
        reviewed_at = self._reviewed_at(item.reviewed_at)
        paragraph = (
            self._required(item.paragraph_reference, "paragraph_reference", 500)
            if item.paragraph_reference else None
        )
        for field, value in (("start_offset", item.start_offset), ("end_offset", item.end_offset)):
            if value is not None and (not isinstance(value, int) or value < 0):
                raise ValueError(f"{field} must be a non-negative integer")
        if (
            item.start_offset is not None and item.end_offset is not None
            and item.end_offset < item.start_offset
        ):
            raise ValueError("end_offset must not precede start_offset")
        with self._lock, self._connect() as db:
            decision = db.execute("""
                SELECT jurisdiction_id FROM legal_case_decisions WHERE record_id=?
            """, (decision_id,)).fetchone()
        if decision is None:
            raise LookupError("decision record does not exist")
        source = self._source(item.archive_id, decision["jurisdiction_id"])
        payload = self.archive.read_content(item.archive_id)
        if not self._excerpt_in_source(excerpt, payload):
            raise ValueError("source_excerpt was not found in archived source bytes")
        if item.provision_node_id is not None:
            node_id = self._required(item.provision_node_id, "provision_node_id", 200)
            with self._lock, self._connect() as db:
                node = db.execute("""
                    SELECT jurisdiction_id, node_type FROM legal_citation_nodes
                    WHERE node_id=?
                """, (node_id,)).fetchone()
            if node is None or node["node_type"] != "legal_provision":
                raise LookupError("linked legal provision node does not exist")
            if node["jurisdiction_id"] != decision["jurisdiction_id"]:
                raise ValueError("linked legal provision jurisdiction mismatch")
        else:
            node_id = None
        text_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()
        excerpt_hash = hashlib.sha256(excerpt.encode("utf-8")).hexdigest()
        component_id = str(uuid4())
        now = datetime.now(timezone.utc).isoformat()
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute("""
                SELECT * FROM legal_case_decision_components
                WHERE decision_record_id=? AND component_type=? AND text_sha256=?
            """, (decision_id, component_type, text_hash)).fetchone()
            if existing is not None:
                db.commit()
                return dict(existing)
            db.execute("""
                INSERT INTO legal_case_decision_components (
                    component_id, decision_record_id, component_type, text_content,
                    text_sha256, archive_id, source_sha256, source_excerpt,
                    excerpt_sha256, provision_node_id, paragraph_reference,
                    start_offset, end_offset, reviewed_by, reviewed_at, recorded_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                component_id, decision_id, component_type, content, text_hash,
                item.archive_id, source["content_sha256"], excerpt, excerpt_hash,
                node_id, paragraph, item.start_offset, item.end_offset,
                reviewer, reviewed_at, now,
            ))
            row = db.execute("""
                SELECT * FROM legal_case_decision_components WHERE component_id=?
            """, (component_id,)).fetchone()
            db.commit()
        return dict(row)

    def add_relation(self, item: DecisionRelation) -> dict[str, Any]:
        jurisdiction = self._required(item.jurisdiction_id, "jurisdiction_id", 200)
        source_id = self._required(item.source_decision_id, "source_decision_id", 200)
        target_id = self._required(item.target_decision_id, "target_decision_id", 200)
        if source_id == target_id:
            raise ValueError("decision cannot be related to itself")
        relation = self._required(item.relation_type, "relation_type", 100)
        if relation not in self._RELATIONS:
            raise ValueError("unsupported relation_type")
        relation_date = (
            self._iso_date(item.relation_date, "relation_date")
            if item.relation_date else None
        )
        excerpt = self._required(item.source_excerpt, "source_excerpt", 20000)
        reviewer = self._required(item.reviewed_by, "reviewed_by", 500)
        reviewed_at = self._reviewed_at(item.reviewed_at)
        notes = item.notes
        if notes is not None and (not isinstance(notes, str) or len(notes) > 4000):
            raise ValueError("notes must be at most 4000 characters")
        source = self._source(item.archive_id, jurisdiction)
        payload = self.archive.read_content(item.archive_id)
        if not self._excerpt_in_source(excerpt, payload):
            raise ValueError("source_excerpt was not found in archived source bytes")
        excerpt_hash = hashlib.sha256(excerpt.encode("utf-8")).hexdigest()
        relation_id = str(uuid4())
        now = datetime.now(timezone.utc).isoformat()
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            decisions = db.execute("""
                SELECT record_id, jurisdiction_id FROM legal_case_decisions
                WHERE record_id IN (?, ?)
            """, (source_id, target_id)).fetchall()
            by_id = {row["record_id"]: row for row in decisions}
            if source_id not in by_id or target_id not in by_id:
                db.rollback()
                raise LookupError("source or target decision does not exist")
            if any(row["jurisdiction_id"] != jurisdiction for row in by_id.values()):
                db.rollback()
                raise ValueError("decision relation jurisdiction mismatch")
            existing = db.execute("""
                SELECT * FROM legal_case_decision_relations
                WHERE jurisdiction_id=? AND source_decision_id=?
                  AND target_decision_id=? AND relation_type=? AND archive_id=?
                  AND excerpt_sha256=?
            """, (jurisdiction, source_id, target_id, relation, item.archive_id,
                  excerpt_hash)).fetchone()
            if existing is not None:
                db.commit()
                return dict(existing)
            db.execute("""
                INSERT INTO legal_case_decision_relations (
                    relation_id, jurisdiction_id, source_decision_id,
                    target_decision_id, relation_type, relation_date, archive_id,
                    source_sha256, source_excerpt, excerpt_sha256, reviewed_by,
                    reviewed_at, notes, recorded_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                relation_id, jurisdiction, source_id, target_id, relation,
                relation_date, item.archive_id, source["content_sha256"],
                excerpt, excerpt_hash, reviewer, reviewed_at, notes, now,
            ))
            row = db.execute("""
                SELECT * FROM legal_case_decision_relations WHERE relation_id=?
            """, (relation_id,)).fetchone()
            db.commit()
        return dict(row)

    def list_decisions(
        self, jurisdiction_id: str, court_id: str | None = None,
        docket_number: str | None = None,
    ) -> list[dict[str, Any]]:
        clauses = ["jurisdiction_id=?"]
        params: list[Any] = [jurisdiction_id]
        if court_id is not None:
            clauses.append("court_id=?")
            params.append(court_id)
        if docket_number is not None:
            clauses.append("docket_number=?")
            params.append(docket_number)
        with self._lock, self._connect() as db:
            rows = db.execute(
                "SELECT * FROM legal_case_decisions WHERE "
                + " AND ".join(clauses)
                + " ORDER BY decision_date, court_id, docket_number",
                params,
            ).fetchall()
        return [dict(row) for row in rows]

    def list_components(
        self, decision_record_id: str, component_type: str | None = None,
    ) -> list[dict[str, Any]]:
        clauses = ["decision_record_id=?"]
        params: list[Any] = [decision_record_id]
        if component_type is not None:
            if component_type not in self._COMPONENTS:
                raise ValueError("unsupported component_type")
            clauses.append("component_type=?")
            params.append(component_type)
        with self._lock, self._connect() as db:
            rows = db.execute(
                "SELECT * FROM legal_case_decision_components WHERE "
                + " AND ".join(clauses)
                + " ORDER BY component_type, recorded_at",
                params,
            ).fetchall()
        return [dict(row) for row in rows]

    def list_relations(
        self, jurisdiction_id: str, decision_record_id: str | None = None,
        relation_type: str | None = None,
    ) -> list[dict[str, Any]]:
        clauses = ["jurisdiction_id=?"]
        params: list[Any] = [jurisdiction_id]
        if decision_record_id is not None:
            clauses.append("(source_decision_id=? OR target_decision_id=?)")
            params.extend((decision_record_id, decision_record_id))
        if relation_type is not None:
            if relation_type not in self._RELATIONS:
                raise ValueError("unsupported relation_type")
            clauses.append("relation_type=?")
            params.append(relation_type)
        with self._lock, self._connect() as db:
            rows = db.execute(
                "SELECT * FROM legal_case_decision_relations WHERE "
                + " AND ".join(clauses)
                + " ORDER BY relation_date, recorded_at",
                params,
            ).fetchall()
        return [dict(row) for row in rows]

    def verify_sources(self, jurisdiction_id: str) -> dict[str, Any]:
        with self._lock, self._connect() as db:
            decision_count = db.execute(
                "SELECT COUNT(*) FROM legal_case_decisions WHERE jurisdiction_id=?",
                (jurisdiction_id,),
            ).fetchone()[0]
            records = []
            for table, key in (
                ("legal_case_decisions", "record_id"),
                ("legal_case_decision_components", "component_id"),
                ("legal_case_decision_relations", "relation_id"),
            ):
                rows = db.execute(
                    f"SELECT {key} AS record_id, archive_id, source_sha256, "
                    "source_excerpt FROM " + table +
                    " WHERE " + ("jurisdiction_id=?" if table !=
                    "legal_case_decision_components" else
                    "decision_record_id IN (SELECT record_id FROM legal_case_decisions "
                    "WHERE jurisdiction_id=?)"),
                    (jurisdiction_id,),
                ).fetchall()
                records.extend(dict(row) for row in rows)
        findings = []
        verified = 0
        for record in records:
            source = self.archive.get(record["archive_id"])
            if (
                source is None or source["jurisdiction_id"] != jurisdiction_id
                or source["rights_status"] != "permitted"
                or source["content_sha256"] != record["source_sha256"]
            ):
                findings.append({"record_id": record["record_id"],
                                 "code": "SOURCE_METADATA_OR_RIGHTS_FAILURE"})
                continue
            try:
                payload = self.archive.read_content(record["archive_id"])
            except (OSError, KeyError, ValueError):
                findings.append({"record_id": record["record_id"],
                                 "code": "SOURCE_READ_OR_HASH_FAILURE"})
                continue
            if hashlib.sha256(payload).hexdigest() != record["source_sha256"]:
                findings.append({"record_id": record["record_id"],
                                 "code": "SOURCE_HASH_MISMATCH"})
                continue
            if not self._excerpt_in_source(record["source_excerpt"], payload):
                findings.append({"record_id": record["record_id"],
                                 "code": "SOURCE_EXCERPT_NOT_FOUND"})
                continue
            verified += 1
        return {
            "decision_count": decision_count,
            "evidence_records_count": len(records),
            "source_records_verified": verified,
            "finding_count": len(findings),
            "findings": findings,
            "source_integrity_verified": bool(records) and verified == len(records),
            "precedential_force_verified": False,
            "legal_effect_verified": False,
            "case_law_coverage_complete": False,
        }

    def status(self) -> dict[str, Any]:
        with self._lock, self._connect() as db:
            row = db.execute("""
                SELECT (SELECT COUNT(*) FROM legal_case_decisions) AS decision_count,
                       (SELECT COUNT(*) FROM legal_case_decision_components)
                           AS component_count,
                       (SELECT COUNT(*) FROM legal_case_decision_relations)
                           AS relation_count
            """).fetchone()
        return {
            "decision_count": row["decision_count"],
            "component_count": row["component_count"],
            "relation_count": row["relation_count"],
            "precedential_force_verified": False,
            "case_law_coverage_complete": False,
        }
