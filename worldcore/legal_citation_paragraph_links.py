"""Evidence-linked legal citation nodes and paragraph-level relationship graph.

Records are manually supplied and source-linked. The graph does not infer legal meaning,
validate the legal correctness of a citation, or certify that an excerpt is complete.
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
class LegalCitationNode:
    jurisdiction_id: str
    node_type: str
    canonical_id: str
    title: str
    source_archive_id: str
    source_excerpt: str
    reviewed_by: str
    reviewed_at: str
    act_id: str | None = None
    provision_id: str | None = None
    version_id: str | None = None
    origin_record_id: str | None = None
    external_reference: str | None = None


@dataclass(frozen=True)
class LegalCitationLink:
    jurisdiction_id: str
    source_node_id: str
    target_node_id: str
    relation_type: str
    source_archive_id: str
    source_excerpt: str
    reviewed_by: str
    reviewed_at: str
    valid_from: str | None = None
    valid_until: str | None = None
    source_offset_start: int | None = None
    source_offset_end: int | None = None
    notes: str | None = None


class LegalCitationParagraphLinkEngine:
    """Append-only registry of legal references and evidence-backed graph edges."""

    _NODE_TYPES = {
        "legal_act", "legal_version", "legal_provision", "amendment",
        "transitional_provision", "obligation", "deadline_determination",
        "court_decision", "eu_act", "international_treaty",
        "administrative_decision", "official_guidance", "other",
    }
    _RELATION_TYPES = {
        "cites", "interprets", "applies", "amends", "repeals", "replaces",
        "implements", "transposes", "supplements", "derives_from",
        "transitional_rule_for", "creates_obligation", "sets_deadline",
        "distinguishes", "overrules", "follows", "refers_to", "other",
    }
    _ORIGIN_TABLES = {
        "legal_version": ("legal_text_versions", "version_id"),
        "legal_provision": ("legal_provision_snapshots", "snapshot_id"),
        "amendment": ("legal_amendment_relations", "relation_id"),
        "transitional_provision": ("legal_transitional_provisions", "record_id"),
        "obligation": ("legal_obligations", "record_id"),
        "deadline_determination": (
            "legal_deadline_determinations", "determination_id"
        ),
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
                CREATE TABLE IF NOT EXISTS legal_citation_nodes (
                    node_id TEXT PRIMARY KEY,
                    jurisdiction_id TEXT NOT NULL,
                    node_type TEXT NOT NULL,
                    canonical_id TEXT NOT NULL,
                    title TEXT NOT NULL,
                    act_id TEXT,
                    provision_id TEXT,
                    version_id TEXT,
                    origin_record_id TEXT,
                    external_reference TEXT,
                    source_archive_id TEXT NOT NULL,
                    source_sha256 TEXT NOT NULL,
                    source_excerpt TEXT NOT NULL,
                    excerpt_sha256 TEXT NOT NULL,
                    reviewed_by TEXT NOT NULL,
                    reviewed_at TEXT NOT NULL,
                    recorded_at TEXT NOT NULL,
                    UNIQUE(jurisdiction_id, node_type, canonical_id)
                )
            """)
            db.execute("""
                CREATE INDEX IF NOT EXISTS idx_legal_citation_nodes_scope
                ON legal_citation_nodes(jurisdiction_id, act_id, provision_id, version_id)
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS legal_citation_links (
                    link_id TEXT PRIMARY KEY,
                    jurisdiction_id TEXT NOT NULL,
                    source_node_id TEXT NOT NULL,
                    target_node_id TEXT NOT NULL,
                    relation_type TEXT NOT NULL,
                    valid_from TEXT,
                    valid_until TEXT,
                    source_archive_id TEXT NOT NULL,
                    source_sha256 TEXT NOT NULL,
                    source_excerpt TEXT NOT NULL,
                    excerpt_sha256 TEXT NOT NULL,
                    source_offset_start INTEGER,
                    source_offset_end INTEGER,
                    reviewed_by TEXT NOT NULL,
                    reviewed_at TEXT NOT NULL,
                    notes TEXT,
                    recorded_at TEXT NOT NULL,
                    UNIQUE(jurisdiction_id, source_node_id, target_node_id,
                           relation_type, source_archive_id, excerpt_sha256,
                           valid_from, valid_until),
                    CHECK(valid_until IS NULL OR valid_from IS NULL OR valid_until > valid_from),
                    CHECK(source_offset_start IS NULL OR source_offset_start >= 0),
                    CHECK(source_offset_end IS NULL OR source_offset_end >= 0),
                    CHECK(source_offset_start IS NULL OR source_offset_end IS NULL
                          OR source_offset_end >= source_offset_start)
                )
            """)
            db.execute("""
                CREATE INDEX IF NOT EXISTS idx_legal_citation_links_source
                ON legal_citation_links(jurisdiction_id, source_node_id, relation_type)
            """)
            db.execute("""
                CREATE INDEX IF NOT EXISTS idx_legal_citation_links_target
                ON legal_citation_links(jurisdiction_id, target_node_id, relation_type)
            """)

    def _connect(self) -> sqlite3.Connection:
        if self._memory_connection is not None:
            return self._memory_connection
        db = sqlite3.connect(self.database_path, timeout=30)
        db.row_factory = sqlite3.Row
        return db

    @staticmethod
    def _required(value: str, field: str, limit: int = 2000) -> str:
        if not isinstance(value, str) or not value.strip() or len(value) > limit:
            raise ValueError(f"{field} must contain 1..{limit} characters")
        return value.strip()

    @staticmethod
    def _date(value: str | None, field: str) -> str | None:
        if value is None:
            return None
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
            raise LookupError("source archive document does not exist")
        if source["jurisdiction_id"] != jurisdiction_id:
            raise ValueError("source archive jurisdiction mismatch")
        if source["rights_status"] != "permitted":
            raise PermissionError("source archive rights must be permitted")
        return source

    def _validate_origin(
        self, node_type: str, origin_record_id: str | None,
        jurisdiction_id: str, act_id: str | None,
    ) -> None:
        if origin_record_id is None:
            return
        mapping = self._ORIGIN_TABLES.get(node_type)
        if mapping is None:
            raise ValueError("origin_record_id is not supported for this node_type")
        table, key = mapping
        with self._lock, self._connect() as db:
            if table == "legal_deadline_determinations":
                row = db.execute("""
                    SELECT o.jurisdiction_id, o.act_id
                    FROM legal_deadline_determinations d
                    JOIN legal_obligations o ON o.record_id=d.obligation_record_id
                    WHERE d.determination_id=?
                """, (origin_record_id,)).fetchone()
            else:
                row = db.execute(
                    f"SELECT jurisdiction_id, act_id FROM {table} WHERE {key}=?",
                    (origin_record_id,),
                ).fetchone()
        if row is None:
            raise LookupError("origin record does not exist")
        if row["jurisdiction_id"] != jurisdiction_id:
            raise ValueError("origin record jurisdiction mismatch")
        if act_id is not None and row["act_id"] != act_id:
            raise ValueError("origin record act_id mismatch")

    def add_node(self, item: LegalCitationNode) -> dict[str, Any]:
        jurisdiction = self._required(item.jurisdiction_id, "jurisdiction_id", 200)
        node_type = self._required(item.node_type, "node_type", 100)
        if node_type not in self._NODE_TYPES:
            raise ValueError("unsupported node_type")
        canonical = self._required(item.canonical_id, "canonical_id", 500)
        title = self._required(item.title, "title", 2000)
        excerpt = self._required(item.source_excerpt, "source_excerpt", 20000)
        reviewer = self._required(item.reviewed_by, "reviewed_by", 500)
        reviewed_at = self._reviewed_at(item.reviewed_at)
        act_id = self._required(item.act_id, "act_id", 200) if item.act_id else None
        provision_id = (
            self._required(item.provision_id, "provision_id", 200)
            if item.provision_id else None
        )
        version_id = (
            self._required(item.version_id, "version_id", 200)
            if item.version_id else None
        )
        origin_id = (
            self._required(item.origin_record_id, "origin_record_id", 200)
            if item.origin_record_id else None
        )
        external = (
            self._required(item.external_reference, "external_reference", 2000)
            if item.external_reference else None
        )
        if node_type == "legal_provision" and (not act_id or not provision_id):
            raise ValueError("legal_provision requires act_id and provision_id")
        if node_type == "legal_version" and (not act_id or not version_id):
            raise ValueError("legal_version requires act_id and version_id")
        if node_type in {"court_decision", "administrative_decision"} and not external:
            raise ValueError("decision nodes require an external_reference")
        self._validate_origin(node_type, origin_id, jurisdiction, act_id)
        source = self._source(item.source_archive_id, jurisdiction)
        excerpt_hash = hashlib.sha256(excerpt.encode("utf-8")).hexdigest()
        now = datetime.now(timezone.utc).isoformat()
        node_id = str(uuid4())
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute("""
                SELECT * FROM legal_citation_nodes
                WHERE jurisdiction_id=? AND node_type=? AND canonical_id=?
            """, (jurisdiction, node_type, canonical)).fetchone()
            if existing is not None:
                db.commit()
                return dict(existing)
            db.execute("""
                INSERT INTO legal_citation_nodes (
                    node_id, jurisdiction_id, node_type, canonical_id, title, act_id,
                    provision_id, version_id, origin_record_id, external_reference,
                    source_archive_id, source_sha256, source_excerpt, excerpt_sha256,
                    reviewed_by, reviewed_at, recorded_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                node_id, jurisdiction, node_type, canonical, title, act_id,
                provision_id, version_id, origin_id, external, item.source_archive_id,
                source["content_sha256"], excerpt, excerpt_hash, reviewer,
                reviewed_at, now,
            ))
            row = db.execute(
                "SELECT * FROM legal_citation_nodes WHERE node_id=?", (node_id,)
            ).fetchone()
            db.commit()
        return dict(row)

    def add_link(self, item: LegalCitationLink) -> dict[str, Any]:
        jurisdiction = self._required(item.jurisdiction_id, "jurisdiction_id", 200)
        source_node_id = self._required(item.source_node_id, "source_node_id", 200)
        target_node_id = self._required(item.target_node_id, "target_node_id", 200)
        relation = self._required(item.relation_type, "relation_type", 100)
        if relation not in self._RELATION_TYPES:
            raise ValueError("unsupported relation_type")
        valid_from = self._date(item.valid_from, "valid_from")
        valid_until = self._date(item.valid_until, "valid_until")
        if valid_from and valid_until and valid_until <= valid_from:
            raise ValueError("valid_until must be later than valid_from")
        if item.source_offset_start is not None and (
            not isinstance(item.source_offset_start, int) or item.source_offset_start < 0
        ):
            raise ValueError("source_offset_start must be a non-negative integer")
        if item.source_offset_end is not None and (
            not isinstance(item.source_offset_end, int) or item.source_offset_end < 0
        ):
            raise ValueError("source_offset_end must be a non-negative integer")
        if (
            item.source_offset_start is not None and item.source_offset_end is not None
            and item.source_offset_end < item.source_offset_start
        ):
            raise ValueError("source_offset_end must not precede source_offset_start")
        excerpt = self._required(item.source_excerpt, "source_excerpt", 20000)
        reviewer = self._required(item.reviewed_by, "reviewed_by", 500)
        reviewed_at = self._reviewed_at(item.reviewed_at)
        notes = item.notes
        if notes is not None and (not isinstance(notes, str) or len(notes) > 4000):
            raise ValueError("notes must be at most 4000 characters")
        source = self._source(item.source_archive_id, jurisdiction)
        excerpt_hash = hashlib.sha256(excerpt.encode("utf-8")).hexdigest()
        now = datetime.now(timezone.utc).isoformat()
        link_id = str(uuid4())
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            nodes = db.execute("""
                SELECT node_id, jurisdiction_id FROM legal_citation_nodes
                WHERE node_id IN (?, ?)
            """, (source_node_id, target_node_id)).fetchall()
            by_id = {row["node_id"]: row for row in nodes}
            if source_node_id not in by_id or target_node_id not in by_id:
                db.rollback()
                raise LookupError("source or target citation node does not exist")
            if (
                by_id[source_node_id]["jurisdiction_id"] != jurisdiction
                or by_id[target_node_id]["jurisdiction_id"] != jurisdiction
            ):
                db.rollback()
                raise ValueError("citation node jurisdiction mismatch")
            existing = db.execute("""
                SELECT * FROM legal_citation_links
                WHERE jurisdiction_id=? AND source_node_id=? AND target_node_id=?
                  AND relation_type=? AND source_archive_id=? AND excerpt_sha256=?
                  AND valid_from IS ? AND valid_until IS ?
            """, (
                jurisdiction, source_node_id, target_node_id, relation,
                item.source_archive_id, excerpt_hash, valid_from, valid_until,
            )).fetchone()
            if existing is not None:
                db.commit()
                return dict(existing)
            db.execute("""
                INSERT INTO legal_citation_links (
                    link_id, jurisdiction_id, source_node_id, target_node_id,
                    relation_type, valid_from, valid_until, source_archive_id,
                    source_sha256, source_excerpt, excerpt_sha256, source_offset_start,
                    source_offset_end, reviewed_by, reviewed_at, notes, recorded_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                link_id, jurisdiction, source_node_id, target_node_id, relation,
                valid_from, valid_until, item.source_archive_id, source["content_sha256"],
                excerpt, excerpt_hash, item.source_offset_start, item.source_offset_end,
                reviewer, reviewed_at, notes, now,
            ))
            row = db.execute(
                "SELECT * FROM legal_citation_links WHERE link_id=?", (link_id,)
            ).fetchone()
            db.commit()
        return dict(row)

    def list_nodes(
        self, jurisdiction_id: str, act_id: str | None = None,
        provision_id: str | None = None,
    ) -> list[dict[str, Any]]:
        clauses = ["jurisdiction_id=?"]
        params: list[Any] = [jurisdiction_id]
        if act_id is not None:
            clauses.append("act_id=?")
            params.append(act_id)
        if provision_id is not None:
            clauses.append("provision_id=?")
            params.append(provision_id)
        with self._lock, self._connect() as db:
            rows = db.execute(
                "SELECT * FROM legal_citation_nodes WHERE "
                + " AND ".join(clauses)
                + " ORDER BY node_type, canonical_id",
                params,
            ).fetchall()
        return [dict(row) for row in rows]

    def list_links(
        self, jurisdiction_id: str, node_id: str | None = None,
        relation_type: str | None = None,
    ) -> list[dict[str, Any]]:
        clauses = ["jurisdiction_id=?"]
        params: list[Any] = [jurisdiction_id]
        if node_id is not None:
            clauses.append("(source_node_id=? OR target_node_id=?)")
            params.extend((node_id, node_id))
        if relation_type is not None:
            if relation_type not in self._RELATION_TYPES:
                raise ValueError("unsupported relation_type")
            clauses.append("relation_type=?")
            params.append(relation_type)
        with self._lock, self._connect() as db:
            rows = db.execute(
                "SELECT * FROM legal_citation_links WHERE "
                + " AND ".join(clauses)
                + " ORDER BY recorded_at, link_id",
                params,
            ).fetchall()
        return [dict(row) for row in rows]

    def verify_sources(self, jurisdiction_id: str) -> dict[str, Any]:
        with self._lock, self._connect() as db:
            nodes = db.execute("""
                SELECT node_id, source_archive_id, source_sha256
                FROM legal_citation_nodes WHERE jurisdiction_id=?
            """, (jurisdiction_id,)).fetchall()
            links = db.execute("""
                SELECT link_id, source_archive_id, source_sha256
                FROM legal_citation_links WHERE jurisdiction_id=?
            """, (jurisdiction_id,)).fetchall()
        findings: list[dict[str, str]] = []
        verified = 0
        for records, key in ((nodes, "node_id"), (links, "link_id")):
            for record in records:
                source = self.archive.get(record["source_archive_id"])
                if source is None or source["jurisdiction_id"] != jurisdiction_id:
                    findings.append({
                        "record_id": record[key],
                        "code": "SOURCE_MISSING_OR_WRONG_JURISDICTION",
                    })
                    continue
                if source["rights_status"] != "permitted":
                    findings.append({
                        "record_id": record[key],
                        "code": "SOURCE_RIGHTS_NOT_PERMITTED",
                    })
                    continue
                if source["content_sha256"] != record["source_sha256"]:
                    findings.append({
                        "record_id": record[key],
                        "code": "SOURCE_HASH_METADATA_MISMATCH",
                    })
                    continue
                try:
                    payload = self.archive.read_content(record["source_archive_id"])
                except (OSError, KeyError, ValueError):
                    findings.append({
                        "record_id": record[key],
                        "code": "SOURCE_READ_OR_INTEGRITY_FAILURE",
                    })
                    continue
                if hashlib.sha256(payload).hexdigest() != record["source_sha256"]:
                    findings.append({
                        "record_id": record[key],
                        "code": "SOURCE_HASH_MISMATCH",
                    })
                    continue
                verified += 1
        total = len(nodes) + len(links)
        return {
            "node_count": len(nodes),
            "link_count": len(links),
            "source_records_verified": verified,
            "finding_count": len(findings),
            "findings": findings,
            "source_integrity_verified": total > 0 and verified == total and not findings,
            "citation_correctness_verified": False,
            "legal_interpretation_verified": False,
            "coverage_complete": False,
        }

    def status(self) -> dict[str, Any]:
        with self._lock, self._connect() as db:
            row = db.execute("""
                SELECT (SELECT COUNT(*) FROM legal_citation_nodes) AS node_count,
                       (SELECT COUNT(*) FROM legal_citation_links) AS link_count
            """).fetchone()
        return {
            "node_count": row["node_count"],
            "link_count": row["link_count"],
            "citation_correctness_verified": False,
            "legal_interpretation_verified": False,
            "coverage_complete": False,
        }
