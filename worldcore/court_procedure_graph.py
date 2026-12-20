"""Evidence-backed graph of court decisions and procedural review relationships.

This module stores sourced facts only. It does not infer case identity, determine
admissibility, calculate deadlines, or decide which remedy is legally available.
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any


class ProcedureGraphError(ValueError):
    """Raised when a decision node, event, or procedural edge is invalid."""


RELATION_TYPES = {
    "appeal_of", "appealed_by", "appeal_decision_in", "upheld_by", "upholds",
    "varied_by", "varies", "reversed_by", "reverses", "quashed_by", "quashes",
    "remanded_to", "remanded_from", "cassation_of", "cassation_decision_in",
    "constitutional_complaint_about", "constitutional_review_of",
    "preliminary_reference_to", "preliminary_ruling_in", "reopening_of",
    "reopened_by", "extraordinary_review_of", "supervisory_review_of",
    "cited_by", "cites", "joined_with", "separated_from", "related_to",
}
EVENT_TYPES = {
    "filing", "registration", "first_instance_decision", "appeal_filed",
    "appeal_admitted", "appeal_rejected", "appeal_withdrawn",
    "appellate_hearing", "appellate_decision", "cassation_filed",
    "cassation_decision", "constitutional_complaint_filed",
    "constitutional_review_decision", "preliminary_reference",
    "preliminary_ruling", "remand", "retrial", "reopening", "execution",
    "finality", "other",
}
STATUSES = {"verified", "machine_extracted", "unverified", "unknown"}
HASH_RE = re.compile(r"^[0-9a-fA-F]{64}$")


def _timestamp(value: datetime) -> str:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ProcedureGraphError("timestamp must be timezone-aware")
    return value.astimezone(timezone.utc).isoformat()


def _day(value: date | str | None) -> str | None:
    if value is None:
        return None
    try:
        parsed = date.fromisoformat(value) if isinstance(value, str) else value
    except ValueError as exc:
        raise ProcedureGraphError("invalid event_date") from exc
    if not isinstance(parsed, date) or isinstance(parsed, datetime):
        raise ProcedureGraphError("invalid event_date")
    return parsed.isoformat()


def _required(*values: str) -> None:
    if any(not isinstance(value, str) or not value.strip() for value in values):
        raise ProcedureGraphError("required identity and evidence fields must be non-empty")


@dataclass(frozen=True)
class DecisionNode:
    decision_id: str
    jurisdiction_id: str
    court_id: str
    decision_type: str
    source_trace_id: str
    source_uri: str
    source_sha256: str
    verification_status: str = "unverified"
    case_id: str | None = None


@dataclass(frozen=True)
class ProcedureEdge:
    edge_id: str
    source_decision_id: str
    target_decision_id: str
    relation_type: str
    source_trace_id: str
    evidence_locator: str
    evidence_status: str
    relation_date: date | None = None


@dataclass(frozen=True)
class ProcedureEvent:
    event_id: str
    decision_id: str
    event_type: str
    event_date: date | None
    source_trace_id: str
    evidence_locator: str
    evidence_status: str
    outcome_code: str | None = None


class CourtProcedureGraph:
    """Append-only, evidence-backed graph for court decisions and review paths."""

    def __init__(self, database: str | Path = ":memory:") -> None:
        self.database = str(database)
        with self._connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS decision_nodes (
                    decision_id TEXT PRIMARY KEY,
                    jurisdiction_id TEXT NOT NULL,
                    court_id TEXT NOT NULL,
                    decision_type TEXT NOT NULL,
                    source_trace_id TEXT NOT NULL,
                    source_uri TEXT NOT NULL,
                    source_sha256 TEXT NOT NULL,
                    verification_status TEXT NOT NULL,
                    case_id TEXT
                );
                CREATE TABLE IF NOT EXISTS procedure_edges (
                    edge_id TEXT PRIMARY KEY,
                    source_decision_id TEXT NOT NULL REFERENCES decision_nodes(decision_id),
                    target_decision_id TEXT NOT NULL REFERENCES decision_nodes(decision_id),
                    relation_type TEXT NOT NULL,
                    source_trace_id TEXT NOT NULL,
                    evidence_locator TEXT NOT NULL,
                    evidence_status TEXT NOT NULL,
                    relation_date TEXT,
                    UNIQUE(source_decision_id, target_decision_id, relation_type, source_trace_id)
                );
                CREATE TABLE IF NOT EXISTS procedure_events (
                    event_id TEXT PRIMARY KEY,
                    decision_id TEXT NOT NULL REFERENCES decision_nodes(decision_id),
                    event_type TEXT NOT NULL,
                    event_date TEXT,
                    source_trace_id TEXT NOT NULL,
                    evidence_locator TEXT NOT NULL,
                    evidence_status TEXT NOT NULL,
                    outcome_code TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_edges_source ON procedure_edges(source_decision_id);
                CREATE INDEX IF NOT EXISTS idx_edges_target ON procedure_edges(target_decision_id);
                CREATE INDEX IF NOT EXISTS idx_events_decision_date ON procedure_events(decision_id, event_date);
            """)

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.database)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        return db

    def add_decision(self, node: DecisionNode) -> DecisionNode:
        _required(node.decision_id, node.jurisdiction_id, node.court_id,
                  node.decision_type, node.source_trace_id, node.source_uri)
        if not HASH_RE.fullmatch(node.source_sha256):
            raise ProcedureGraphError("source_sha256 must be 64 hexadecimal characters")
        if node.verification_status not in {"pending", "machine_extracted", "reviewed",
                                            "verified_against_original", "disputed", "rejected",
                                            "unverified"}:
            raise ProcedureGraphError("invalid verification_status")
        values = (node.decision_id, node.jurisdiction_id, node.court_id,
                  node.decision_type, node.source_trace_id, node.source_uri,
                  node.source_sha256.lower(), node.verification_status, node.case_id)
        with self._connect() as db:
            row = db.execute("SELECT * FROM decision_nodes WHERE decision_id=?",
                             (node.decision_id,)).fetchone()
            if row:
                if tuple(row) != values:
                    raise ProcedureGraphError("conflicting duplicate decision_id")
                return node
            db.execute("INSERT INTO decision_nodes VALUES (?,?,?,?,?,?,?,?,?)", values)
        return node

    def add_edge(self, edge: ProcedureEdge) -> ProcedureEdge:
        _required(edge.edge_id, edge.source_decision_id, edge.target_decision_id,
                  edge.source_trace_id, edge.evidence_locator)
        if edge.source_decision_id == edge.target_decision_id:
            raise ProcedureGraphError("self-referential procedural edge is not allowed")
        if edge.relation_type not in RELATION_TYPES:
            raise ProcedureGraphError("unsupported relation_type")
        if edge.evidence_status not in STATUSES:
            raise ProcedureGraphError("invalid evidence_status")
        day = _day(edge.relation_date)
        values = (edge.edge_id, edge.source_decision_id, edge.target_decision_id,
                  edge.relation_type, edge.source_trace_id, edge.evidence_locator,
                  edge.evidence_status, day)
        with self._connect() as db:
            for decision_id in (edge.source_decision_id, edge.target_decision_id):
                if db.execute("SELECT 1 FROM decision_nodes WHERE decision_id=?",
                              (decision_id,)).fetchone() is None:
                    raise ProcedureGraphError(f"unknown decision node: {decision_id}")
            row = db.execute("SELECT * FROM procedure_edges WHERE edge_id=?",
                             (edge.edge_id,)).fetchone()
            if row:
                if tuple(row) != values:
                    raise ProcedureGraphError("conflicting duplicate edge_id")
                return edge
            duplicate = db.execute(
                """SELECT * FROM procedure_edges WHERE source_decision_id=?
                AND target_decision_id=? AND relation_type=? AND source_trace_id=?""",
                (edge.source_decision_id, edge.target_decision_id,
                 edge.relation_type, edge.source_trace_id)).fetchone()
            if duplicate:
                if tuple(duplicate) != values:
                    raise ProcedureGraphError("conflicting duplicate relationship")
                return edge
            db.execute("INSERT INTO procedure_edges VALUES (?,?,?,?,?,?,?,?)", values)
        return edge

    def add_event(self, event: ProcedureEvent) -> ProcedureEvent:
        _required(event.event_id, event.decision_id, event.source_trace_id,
                  event.evidence_locator)
        if event.event_type not in EVENT_TYPES or event.evidence_status not in STATUSES:
            raise ProcedureGraphError("invalid event_type or evidence_status")
        day = _day(event.event_date)
        values = (event.event_id, event.decision_id, event.event_type, day,
                  event.source_trace_id, event.evidence_locator,
                  event.evidence_status, event.outcome_code)
        with self._connect() as db:
            if db.execute("SELECT 1 FROM decision_nodes WHERE decision_id=?",
                          (event.decision_id,)).fetchone() is None:
                raise ProcedureGraphError("unknown decision node")
            row = db.execute("SELECT * FROM procedure_events WHERE event_id=?",
                             (event.event_id,)).fetchone()
            if row:
                if tuple(row) != values:
                    raise ProcedureGraphError("conflicting duplicate event_id")
                return event
            db.execute("INSERT INTO procedure_events VALUES (?,?,?,?,?,?,?,?)", values)
        return event

    def get_decision_history(self, decision_id: str) -> dict[str, Any]:
        with self._connect() as db:
            node = db.execute("SELECT * FROM decision_nodes WHERE decision_id=?",
                              (decision_id,)).fetchone()
            if node is None:
                raise ProcedureGraphError("unknown decision node")
            outgoing = db.execute(
                "SELECT * FROM procedure_edges WHERE source_decision_id=? ORDER BY relation_date, edge_id",
                (decision_id,)).fetchall()
            incoming = db.execute(
                "SELECT * FROM procedure_edges WHERE target_decision_id=? ORDER BY relation_date, edge_id",
                (decision_id,)).fetchall()
            events = db.execute(
                "SELECT * FROM procedure_events WHERE decision_id=? ORDER BY event_date, event_id",
                (decision_id,)).fetchall()
        return {
            "decision": dict(node),
            "outgoing_relations": [dict(row) for row in outgoing],
            "incoming_relations": [dict(row) for row in incoming],
            "events": [dict(row) for row in events],
            "case_identity_inferred": False,
            "appeal_admissibility_determined": False,
            "procedural_history_complete": False,
        }

    def coverage_status(self) -> dict[str, int | bool]:
        with self._connect() as db:
            nodes = db.execute("SELECT COUNT(*) FROM decision_nodes").fetchone()[0]
            edges = db.execute("SELECT COUNT(*) FROM procedure_edges").fetchone()[0]
            events = db.execute("SELECT COUNT(*) FROM procedure_events").fetchone()[0]
            linked = db.execute(
                "SELECT COUNT(DISTINCT source_decision_id) FROM procedure_edges"
            ).fetchone()[0]
        return {
            "decision_nodes": nodes,
            "procedural_relations": edges,
            "procedural_events": events,
            "decisions_with_outgoing_relations": linked,
            "appeal_graph_complete": False,
            "national_decision_coverage_complete": False,
        }
