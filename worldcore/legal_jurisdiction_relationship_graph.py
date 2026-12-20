"""Jurisdiction-scoped legal relationship graph and consistency audit.

Stores evidence-referenced legal graph metadata. It detects structural and temporal
inconsistencies but never decides legal effect, applicability, or interpretation.
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from contextlib import closing
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4


_NODE_TYPES = {
    "legal_act", "legal_version", "legal_provision", "amendment",
    "transitional_provision", "court_decision", "treaty", "eu_act",
    "obligation", "deadline", "administrative_decision", "other",
}
_RELATIONS = {
    "cites", "interprets", "applies", "amends", "partially_amends",
    "repeals", "replaces", "corrects", "supplements", "implements",
    "transposes", "derives_from", "transitional_rule_for",
    "creates_obligation", "sets_deadline", "follows", "distinguishes",
    "overrules", "refers_to",
}
_CYCLE_SENSITIVE = {"amends", "partially_amends", "replaces", "derives_from"}
_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,199}$")
_JURISDICTION = re.compile(r"^[A-Z]{2}(?:-[A-Z0-9]{1,6})?$")


class LegalJurisdictionGraphError(ValueError):
    """Raised for invalid legal graph metadata."""


def _required(value: Any, field: str, limit: int = 2000) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise LegalJurisdictionGraphError(f"{field} must contain 1..{limit} characters")
    return value.strip()


def _date(value: str | None, field: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise LegalJurisdictionGraphError(f"{field} must be YYYY-MM-DD")
    try:
        parsed = date.fromisoformat(value)
    except ValueError as exc:
        raise LegalJurisdictionGraphError(f"{field} must be YYYY-MM-DD") from exc
    if parsed.isoformat() != value:
        raise LegalJurisdictionGraphError(f"{field} must be canonical YYYY-MM-DD")
    return value


class LegalJurisdictionRelationshipGraph:
    """Append-only graph of legal entities and sourced relationships."""

    def __init__(self, database_path: str | Path = "data/legal_jurisdiction_graph.db"):
        self.database_path = str(database_path)
        Path(self.database_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("PRAGMA synchronous=FULL")
            db.executescript("""
                CREATE TABLE IF NOT EXISTS legal_jurisdiction_graph_nodes (
                    node_id TEXT PRIMARY KEY,
                    jurisdiction_id TEXT NOT NULL,
                    entity_type TEXT NOT NULL,
                    canonical_id TEXT NOT NULL,
                    title TEXT NOT NULL,
                    valid_from TEXT,
                    valid_until TEXT,
                    source_ref TEXT NOT NULL,
                    source_excerpt_sha256 TEXT NOT NULL,
                    reviewed_by TEXT NOT NULL,
                    reviewed_at TEXT NOT NULL,
                    recorded_at TEXT NOT NULL,
                    UNIQUE(jurisdiction_id, entity_type, canonical_id),
                    CHECK(valid_until IS NULL OR valid_from IS NULL OR valid_until > valid_from)
                );
                CREATE INDEX IF NOT EXISTS idx_legal_jur_graph_nodes
                    ON legal_jurisdiction_graph_nodes(jurisdiction_id, canonical_id);
                CREATE TABLE IF NOT EXISTS legal_jurisdiction_graph_edges (
                    edge_id TEXT PRIMARY KEY,
                    source_jurisdiction_id TEXT NOT NULL,
                    source_canonical_id TEXT NOT NULL,
                    target_jurisdiction_id TEXT NOT NULL,
                    target_canonical_id TEXT NOT NULL,
                    relation_type TEXT NOT NULL,
                    valid_from TEXT,
                    valid_until TEXT,
                    source_ref TEXT NOT NULL,
                    source_excerpt_sha256 TEXT NOT NULL,
                    reviewed_by TEXT NOT NULL,
                    reviewed_at TEXT NOT NULL,
                    recorded_at TEXT NOT NULL,
                    UNIQUE(source_jurisdiction_id, source_canonical_id,
                           target_jurisdiction_id, target_canonical_id,
                           relation_type, valid_from, valid_until, source_ref),
                    CHECK(valid_until IS NULL OR valid_from IS NULL OR valid_until > valid_from)
                );
                CREATE INDEX IF NOT EXISTS idx_legal_jur_graph_edges_source
                    ON legal_jurisdiction_graph_edges(
                        source_jurisdiction_id, source_canonical_id);
                CREATE INDEX IF NOT EXISTS idx_legal_jur_graph_edges_target
                    ON legal_jurisdiction_graph_edges(
                        target_jurisdiction_id, target_canonical_id);
            """)

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.database_path, timeout=30)
        db.row_factory = sqlite3.Row
        return db

    @staticmethod
    def _jurisdiction(value: str, field: str) -> str:
        value = _required(value, field, 16).upper()
        if not _JURISDICTION.fullmatch(value):
            raise LegalJurisdictionGraphError(f"{field} must be ISO-style jurisdiction code")
        return value

    @staticmethod
    def _reviewed_at(value: str) -> str:
        value = _required(value, "reviewed_at", 80)
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise LegalJurisdictionGraphError(
                "reviewed_at must be timezone-aware ISO-8601"
            ) from exc
        if parsed.tzinfo is None or parsed > datetime.now(timezone.utc):
            raise LegalJurisdictionGraphError(
                "reviewed_at must be past or present and timezone-aware"
            )
        return parsed.astimezone(timezone.utc).isoformat()

    @staticmethod
    def _excerpt_hash(value: str) -> str:
        excerpt = _required(value, "source_excerpt", 20000)
        return hashlib.sha256(excerpt.encode("utf-8")).hexdigest()

    def add_node(
        self, *, jurisdiction_id: str, entity_type: str, canonical_id: str,
        title: str, source_ref: str, source_excerpt: str, reviewed_by: str,
        reviewed_at: str, valid_from: str | None = None,
        valid_until: str | None = None,
    ) -> dict[str, Any]:
        jurisdiction = self._jurisdiction(jurisdiction_id, "jurisdiction_id")
        entity_type = _required(entity_type, "entity_type", 80)
        if entity_type not in _NODE_TYPES:
            raise LegalJurisdictionGraphError("unsupported entity_type")
        canonical = _required(canonical_id, "canonical_id", 200)
        if not _ID.fullmatch(canonical):
            raise LegalJurisdictionGraphError("canonical_id format is invalid")
        title = _required(title, "title", 2000)
        source_ref = _required(source_ref, "source_ref", 2000)
        source_hash = self._excerpt_hash(source_excerpt)
        reviewer = _required(reviewed_by, "reviewed_by", 500)
        reviewed = self._reviewed_at(reviewed_at)
        start = _date(valid_from, "valid_from")
        end = _date(valid_until, "valid_until")
        if start and end and end <= start:
            raise LegalJurisdictionGraphError("valid_until must be later than valid_from")
        now = datetime.now(timezone.utc).isoformat()
        with closing(self._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute("""
                SELECT * FROM legal_jurisdiction_graph_nodes
                WHERE jurisdiction_id=? AND entity_type=? AND canonical_id=?
            """, (jurisdiction, entity_type, canonical)).fetchone()
            if existing:
                if (existing["title"] != title or existing["source_ref"] != source_ref
                        or existing["source_excerpt_sha256"] != source_hash
                        or existing["valid_from"] != start
                        or existing["valid_until"] != end):
                    db.rollback()
                    raise LegalJurisdictionGraphError("GRAPH_NODE_ID_CONFLICT")
                db.commit()
                return dict(existing)
            node_id = str(uuid4())
            db.execute("""
                INSERT INTO legal_jurisdiction_graph_nodes(
                    node_id, jurisdiction_id, entity_type, canonical_id, title,
                    valid_from, valid_until, source_ref, source_excerpt_sha256,
                    reviewed_by, reviewed_at, recorded_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (node_id, jurisdiction, entity_type, canonical, title, start, end,
                  source_ref, source_hash, reviewer, reviewed, now))
            row = db.execute(
                "SELECT * FROM legal_jurisdiction_graph_nodes WHERE node_id=?",
                (node_id,),
            ).fetchone()
            db.commit()
        return dict(row)

    def add_edge(
        self, *, source_jurisdiction_id: str, source_canonical_id: str,
        target_jurisdiction_id: str, target_canonical_id: str,
        relation_type: str, source_ref: str, source_excerpt: str,
        reviewed_by: str, reviewed_at: str, valid_from: str | None = None,
        valid_until: str | None = None, allow_cross_jurisdiction: bool = False,
    ) -> dict[str, Any]:
        source_j = self._jurisdiction(source_jurisdiction_id, "source_jurisdiction_id")
        target_j = self._jurisdiction(target_jurisdiction_id, "target_jurisdiction_id")
        source_id = _required(source_canonical_id, "source_canonical_id", 200)
        target_id = _required(target_canonical_id, "target_canonical_id", 200)
        if not _ID.fullmatch(source_id) or not _ID.fullmatch(target_id):
            raise LegalJurisdictionGraphError("canonical identifier format is invalid")
        relation = _required(relation_type, "relation_type", 80)
        if relation not in _RELATIONS:
            raise LegalJurisdictionGraphError("unsupported relation_type")
        if source_j != target_j and not allow_cross_jurisdiction:
            raise LegalJurisdictionGraphError("cross-jurisdiction edge requires explicit permission")
        if source_j == target_j and source_id == target_id and relation in _CYCLE_SENSITIVE:
            raise LegalJurisdictionGraphError("cycle-sensitive self-edge is not allowed")
        start = _date(valid_from, "valid_from")
        end = _date(valid_until, "valid_until")
        if start and end and end <= start:
            raise LegalJurisdictionGraphError("valid_until must be later than valid_from")
        source_ref = _required(source_ref, "source_ref", 2000)
        source_hash = self._excerpt_hash(source_excerpt)
        reviewer = _required(reviewed_by, "reviewed_by", 500)
        reviewed = self._reviewed_at(reviewed_at)
        now = datetime.now(timezone.utc).isoformat()
        with closing(self._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            duplicate = db.execute("""
                SELECT * FROM legal_jurisdiction_graph_edges
                WHERE source_jurisdiction_id=? AND source_canonical_id=?
                  AND target_jurisdiction_id=? AND target_canonical_id=?
                  AND relation_type=? AND valid_from IS ? AND valid_until IS ?
                  AND source_ref=?
            """, (source_j, source_id, target_j, target_id, relation,
                  start, end, source_ref)).fetchone()
            if duplicate:
                if duplicate["source_excerpt_sha256"] != source_hash:
                    db.rollback()
                    raise LegalJurisdictionGraphError("GRAPH_EDGE_EVIDENCE_CONFLICT")
                db.commit()
                return dict(duplicate)
            if source_j == target_j and relation in _CYCLE_SENSITIVE:
                frontier = [target_id]
                visited: set[str] = set()
                while frontier:
                    current = frontier.pop()
                    if current == source_id:
                        db.rollback()
                        raise LegalJurisdictionGraphError("GRAPH_CYCLE_DETECTED")
                    if current in visited:
                        continue
                    visited.add(current)
                    rows = db.execute("""
                        SELECT target_canonical_id
                        FROM legal_jurisdiction_graph_edges
                        WHERE source_jurisdiction_id=? AND source_canonical_id=?
                          AND target_jurisdiction_id=?
                          AND relation_type IN ('amends','partially_amends','replaces','derives_from')
                    """, (source_j, current, source_j)).fetchall()
                    frontier.extend(row["target_canonical_id"] for row in rows)
            edge_id = str(uuid4())
            db.execute("""
                INSERT INTO legal_jurisdiction_graph_edges(
                    edge_id, source_jurisdiction_id, source_canonical_id,
                    target_jurisdiction_id, target_canonical_id, relation_type,
                    valid_from, valid_until, source_ref, source_excerpt_sha256,
                    reviewed_by, reviewed_at, recorded_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (edge_id, source_j, source_id, target_j, target_id, relation,
                  start, end, source_ref, source_hash, reviewer, reviewed, now))
            row = db.execute(
                "SELECT * FROM legal_jurisdiction_graph_edges WHERE edge_id=?",
                (edge_id,),
            ).fetchone()
            db.commit()
        return dict(row)

    def audit(self, *, jurisdiction_id: str | None = None) -> dict[str, Any]:
        jurisdiction = (
            self._jurisdiction(jurisdiction_id, "jurisdiction_id")
            if jurisdiction_id else None
        )
        with closing(self._connect()) as db:
            if jurisdiction:
                nodes = db.execute("""
                    SELECT * FROM legal_jurisdiction_graph_nodes
                    WHERE jurisdiction_id=?
                """, (jurisdiction,)).fetchall()
                edges = db.execute("""
                    SELECT * FROM legal_jurisdiction_graph_edges
                    WHERE source_jurisdiction_id=? OR target_jurisdiction_id=?
                """, (jurisdiction, jurisdiction)).fetchall()
            else:
                nodes = db.execute(
                    "SELECT * FROM legal_jurisdiction_graph_nodes"
                ).fetchall()
                edges = db.execute(
                    "SELECT * FROM legal_jurisdiction_graph_edges"
                ).fetchall()
        node_map = {
            (row["jurisdiction_id"], row["canonical_id"]): dict(row)
            for row in nodes
        }
        findings: list[dict[str, str]] = []
        for edge in edges:
            source_key = (edge["source_jurisdiction_id"], edge["source_canonical_id"])
            target_key = (edge["target_jurisdiction_id"], edge["target_canonical_id"])
            source = node_map.get(source_key)
            target = node_map.get(target_key)
            if source is None:
                findings.append({"code": "UNRESOLVED_SOURCE_NODE",
                                 "edge_id": edge["edge_id"],
                                 "detail": f"{source_key[0]}:{source_key[1]}"})
            if target is None:
                findings.append({"code": "UNRESOLVED_TARGET_NODE",
                                 "edge_id": edge["edge_id"],
                                 "detail": f"{target_key[0]}:{target_key[1]}"})
            if edge["source_jurisdiction_id"] != edge["target_jurisdiction_id"]:
                findings.append({"code": "CROSS_JURISDICTION_EDGE",
                                 "edge_id": edge["edge_id"],
                                 "detail": "cross-jurisdiction relation requires legal review"})
            for label, node in (("source", source), ("target", target)):
                if node is None:
                    continue
                start = node["valid_from"]
                end = node["valid_until"]
                edge_start = edge["valid_from"]
                edge_end = edge["valid_until"]
                if edge_start and end and edge_start >= end:
                    findings.append({"code": f"{label.upper()}_OUTSIDE_TEMPORAL_SCOPE",
                                     "edge_id": edge["edge_id"],
                                     "detail": "edge begins at or after node validity end"})
                if edge_end and start and edge_end <= start:
                    findings.append({"code": f"{label.upper()}_OUTSIDE_TEMPORAL_SCOPE",
                                     "edge_id": edge["edge_id"],
                                     "detail": "edge ends at or before node validity start"})
        return {
            "jurisdiction_id": jurisdiction,
            "node_count": len(nodes),
            "edge_count": len(edges),
            "finding_count": len(findings),
            "findings": findings,
            "graph_structure_checked": True,
            "legal_relationships_verified": False,
            "legal_effect_verified": False,
            "legal_coverage_complete": False,
            "manual_legal_review_required": True,
        }

    def status(self) -> dict[str, Any]:
        with closing(self._connect()) as db:
            nodes = db.execute(
                "SELECT COUNT(*) FROM legal_jurisdiction_graph_nodes"
            ).fetchone()[0]
            edges = db.execute(
                "SELECT COUNT(*) FROM legal_jurisdiction_graph_edges"
            ).fetchone()[0]
            jurisdictions = db.execute("""
                SELECT COUNT(DISTINCT jurisdiction_id)
                FROM legal_jurisdiction_graph_nodes
            """).fetchone()[0]
        return {
            "node_count": nodes,
            "edge_count": edges,
            "jurisdiction_count": jurisdictions,
            "legal_relationships_verified": False,
            "legal_coverage_complete": False,
        }
