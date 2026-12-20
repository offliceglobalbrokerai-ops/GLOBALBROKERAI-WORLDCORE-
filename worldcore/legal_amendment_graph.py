"""Validated graph of legal amendment relationships.

This graph stores sourced relationship metadata only. It does not derive legal effects,
reconstruct statutory text, or claim that a source document proves the relationship.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from threading import RLock
from typing import Any
from uuid import uuid4

from .legal_raw_archive import LegalRawArchive

_RELATIONS = {
    "amends", "repeals", "replaces", "corrects", "supplements",
    "implements", "transposes", "partially_amends",
}


@dataclass(frozen=True)
class AmendmentEdge:
    jurisdiction_id: str
    amending_act_id: str
    amended_act_id: str
    relation_type: str
    published_on: str
    effective_from: str
    source_archive_id: str
    provision_reference: str | None = None


class LegalAmendmentGraph:
    """Append-only, cycle-checked graph backed by SQLite."""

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
                CREATE TABLE IF NOT EXISTS legal_amendment_graph_edges (
                    edge_id TEXT PRIMARY KEY,
                    jurisdiction_id TEXT NOT NULL,
                    amending_act_id TEXT NOT NULL,
                    amended_act_id TEXT NOT NULL,
                    relation_type TEXT NOT NULL,
                    published_on TEXT NOT NULL,
                    effective_from TEXT NOT NULL,
                    source_archive_id TEXT NOT NULL,
                    source_sha256 TEXT NOT NULL,
                    provision_reference TEXT,
                    recorded_at TEXT NOT NULL,
                    UNIQUE(jurisdiction_id, amending_act_id, amended_act_id,
                            relation_type, effective_from, source_archive_id,
                            provision_reference)
                )
            """)
            db.execute("""
                CREATE INDEX IF NOT EXISTS idx_amendment_graph_target
                ON legal_amendment_graph_edges(jurisdiction_id, amended_act_id, effective_from)
            """)
            db.execute("""
                CREATE INDEX IF NOT EXISTS idx_amendment_graph_source
                ON legal_amendment_graph_edges(jurisdiction_id, amending_act_id, effective_from)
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
    def _id(value: str, field: str) -> str:
        if not isinstance(value, str) or not value.strip() or len(value) > 200:
            raise ValueError(f"{field} must contain 1..200 characters")
        return value.strip()

    def add_edge(self, edge: AmendmentEdge) -> dict[str, Any]:
        jurisdiction = self._id(edge.jurisdiction_id, "jurisdiction_id")
        source_act = self._id(edge.amending_act_id, "amending_act_id")
        target_act = self._id(edge.amended_act_id, "amended_act_id")
        if source_act == target_act:
            raise ValueError("an act cannot amend itself")
        if edge.relation_type not in _RELATIONS:
            raise ValueError("unsupported relation_type")
        published = self._date(edge.published_on, "published_on")
        effective = self._date(edge.effective_from, "effective_from")
        if edge.provision_reference is not None and (
            not edge.provision_reference.strip() or len(edge.provision_reference) > 500
        ):
            raise ValueError("provision_reference must contain 1..500 characters")
        evidence = self.archive.get(edge.source_archive_id)
        if evidence is None:
            raise LookupError("source archive document does not exist")
        if evidence["jurisdiction_id"] != jurisdiction:
            raise ValueError("source evidence jurisdiction mismatch")
        if evidence["rights_status"] != "permitted":
            raise PermissionError("source evidence must have permitted rights")

        now = datetime.now(timezone.utc).isoformat()
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            duplicate = db.execute("""
                SELECT * FROM legal_amendment_graph_edges
                WHERE jurisdiction_id=? AND amending_act_id=? AND amended_act_id=?
                  AND relation_type=? AND effective_from=? AND source_archive_id=?
                  AND provision_reference IS ?
            """, (jurisdiction, source_act, target_act, edge.relation_type,
                  effective, edge.source_archive_id, edge.provision_reference)).fetchone()
            if duplicate is not None:
                db.commit()
                return dict(duplicate)

            # A cycle would make chronological lineage ambiguous. Reject it conservatively.
            frontier = [target_act]
            visited = set()
            while frontier:
                current = frontier.pop()
                if current == source_act:
                    db.rollback()
                    raise ValueError("amendment edge would create a cycle")
                if current in visited:
                    continue
                visited.add(current)
                rows = db.execute("""
                    SELECT amended_act_id FROM legal_amendment_graph_edges
                    WHERE jurisdiction_id=? AND amending_act_id=?
                """, (jurisdiction, current)).fetchall()
                frontier.extend(row["amended_act_id"] for row in rows)

            edge_id = str(uuid4())
            db.execute("""
                INSERT INTO legal_amendment_graph_edges (
                    edge_id, jurisdiction_id, amending_act_id, amended_act_id,
                    relation_type, published_on, effective_from, source_archive_id,
                    source_sha256, provision_reference, recorded_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (edge_id, jurisdiction, source_act, target_act, edge.relation_type,
                  published, effective, edge.source_archive_id, evidence["content_sha256"],
                  edge.provision_reference, now))
            row = db.execute(
                "SELECT * FROM legal_amendment_graph_edges WHERE edge_id=?", (edge_id,)
            ).fetchone()
            db.commit()
        return dict(row)

    def incoming(self, jurisdiction_id: str, act_id: str) -> list[dict[str, Any]]:
        with self._lock, self._connect() as db:
            rows = db.execute("""
                SELECT * FROM legal_amendment_graph_edges
                WHERE jurisdiction_id=? AND amended_act_id=?
                ORDER BY effective_from, amending_act_id, edge_id
            """, (jurisdiction_id, act_id)).fetchall()
        return [dict(row) for row in rows]

    def outgoing(self, jurisdiction_id: str, act_id: str) -> list[dict[str, Any]]:
        with self._lock, self._connect() as db:
            rows = db.execute("""
                SELECT * FROM legal_amendment_graph_edges
                WHERE jurisdiction_id=? AND amending_act_id=?
                ORDER BY effective_from, amended_act_id, edge_id
            """, (jurisdiction_id, act_id)).fetchall()
        return [dict(row) for row in rows]

    def graph_status(self) -> dict[str, Any]:
        with self._lock, self._connect() as db:
            row = db.execute("""
                SELECT COUNT(*) AS edge_count,
                       COUNT(DISTINCT jurisdiction_id || ':' || amending_act_id) AS source_act_count,
                       COUNT(DISTINCT jurisdiction_id || ':' || amended_act_id) AS target_act_count
                FROM legal_amendment_graph_edges
            """).fetchone()
        return {
            "edge_count": row["edge_count"],
            "source_act_count": row["source_act_count"],
            "target_act_count": row["target_act_count"],
            "source_hashes_recorded": True,
            "legal_relationships_verified": False,
        }
