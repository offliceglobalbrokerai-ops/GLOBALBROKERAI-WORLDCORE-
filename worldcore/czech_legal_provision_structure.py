"""Versioned hierarchical structure registry for Czech legal acts.

Stores reviewed structural fragments and their exact text/source provenance. It does not parse
official documents, infer legal meaning, or certify that a structure is complete.
"""
from __future__ import annotations

import hashlib
import sqlite3
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from threading import RLock
from typing import Any, Iterable

from .legal_raw_archive import LegalRawArchive

_NODE_TYPES = {
    "part", "chapter", "division", "section", "subsection", "article",
    "paragraph", "subparagraph", "letter", "point", "annex", "fragment",
    "preamble", "footnote", "closing_provision",
}
_ID_CHARS = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._:/-")


@dataclass(frozen=True)
class LegalStructureNode:
    jurisdiction_id: str
    act_id: str
    version_id: str
    node_id: str
    node_type: str
    label: str
    ordinal: int
    effective_from: str
    effective_until: str | None
    source_archive_id: str
    source_excerpt: str
    extraction_method: str
    reviewed_by: str
    reviewed_at: str
    text: str = ""
    parent_node_id: str | None = None
    citation_fragment: str | None = None


class LegalProvisionStructureError(ValueError):
    """Invalid or inconsistent legal structure metadata."""


class CzechLegalProvisionStructureRegistry:
    """Append-only registry for provision hierarchy nodes and temporal versions."""

    def __init__(
        self, archive: LegalRawArchive,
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
                CREATE TABLE IF NOT EXISTS legal_structure_nodes (
                    jurisdiction_id TEXT NOT NULL,
                    act_id TEXT NOT NULL,
                    version_id TEXT NOT NULL,
                    node_id TEXT NOT NULL,
                    parent_node_id TEXT,
                    node_type TEXT NOT NULL,
                    label TEXT NOT NULL,
                    ordinal INTEGER NOT NULL,
                    citation_fragment TEXT,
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
                    PRIMARY KEY(jurisdiction_id, act_id, version_id, node_id),
                    UNIQUE(jurisdiction_id, act_id, version_id, parent_node_id, ordinal),
                    CHECK(effective_until IS NULL OR effective_until > effective_from),
                    CHECK(ordinal >= 0)
                )
            """)
            db.execute("""
                CREATE INDEX IF NOT EXISTS idx_legal_structure_parent
                ON legal_structure_nodes(jurisdiction_id, act_id, version_id, parent_node_id, ordinal)
            """)

    def _connect(self) -> sqlite3.Connection:
        if self._memory_connection is not None:
            return self._memory_connection
        db = sqlite3.connect(self.database_path, timeout=30)
        db.row_factory = sqlite3.Row
        return db

    @staticmethod
    def _identifier(value: Any, field: str, limit: int = 200) -> str:
        if (not isinstance(value, str) or not value or len(value) > limit
                or any(char not in _ID_CHARS for char in value)):
            raise LegalProvisionStructureError(f"{field} must be a valid 1..{limit} character identifier")
        return value

    @staticmethod
    def _required(value: Any, field: str, limit: int = 10000) -> str:
        if not isinstance(value, str) or not value.strip() or len(value) > limit:
            raise LegalProvisionStructureError(f"{field} must contain 1..{limit} characters")
        return value.strip()

    @staticmethod
    def _date(value: Any, field: str, optional: bool = False) -> str | None:
        if value is None and optional:
            return None
        if not isinstance(value, str):
            raise LegalProvisionStructureError(f"{field} must be YYYY-MM-DD")
        try:
            parsed = date.fromisoformat(value)
        except ValueError as exc:
            raise LegalProvisionStructureError(f"{field} must be YYYY-MM-DD") from exc
        if parsed.isoformat() != value:
            raise LegalProvisionStructureError(f"{field} must use canonical YYYY-MM-DD")
        return value

    def _prepare(self, node: LegalStructureNode) -> dict[str, Any]:
        jurisdiction = self._identifier(node.jurisdiction_id, "jurisdiction_id")
        act = self._identifier(node.act_id, "act_id")
        version = self._identifier(node.version_id, "version_id")
        node_id = self._identifier(node.node_id, "node_id")
        parent = self._identifier(node.parent_node_id, "parent_node_id") if node.parent_node_id else None
        if node.node_type not in _NODE_TYPES:
            raise LegalProvisionStructureError("unsupported node_type")
        label = self._required(node.label, "label", 500)
        if isinstance(node.ordinal, bool) or not isinstance(node.ordinal, int) or node.ordinal < 0:
            raise LegalProvisionStructureError("ordinal must be a non-negative integer")
        start = self._date(node.effective_from, "effective_from")
        end = self._date(node.effective_until, "effective_until", optional=True)
        if end is not None and end <= start:
            raise LegalProvisionStructureError("effective_until must be later than effective_from")
        if not isinstance(node.text, str) or len(node.text) > 2_000_000:
            raise LegalProvisionStructureError("text must be a string up to 2,000,000 characters")
        excerpt = self._required(node.source_excerpt, "source_excerpt")
        method = self._required(node.extraction_method, "extraction_method", 500)
        reviewer = self._required(node.reviewed_by, "reviewed_by", 500)
        if not isinstance(node.reviewed_at, str):
            raise LegalProvisionStructureError("reviewed_at must be timezone-aware ISO-8601")
        try:
            reviewed = datetime.fromisoformat(node.reviewed_at.replace("Z", "+00:00"))
        except ValueError as exc:
            raise LegalProvisionStructureError("reviewed_at must be timezone-aware ISO-8601") from exc
        if reviewed.tzinfo is None or reviewed > datetime.now(timezone.utc):
            raise LegalProvisionStructureError("reviewed_at must be a past or present timezone-aware timestamp")
        fragment = node.citation_fragment
        if fragment is not None:
            fragment = self._required(fragment, "citation_fragment", 1000)
            if not fragment.startswith("#"):
                raise LegalProvisionStructureError("citation_fragment must begin with #")
        evidence = self.archive.get(node.source_archive_id)
        if evidence is None:
            raise LookupError("source archive document does not exist")
        if evidence["jurisdiction_id"] != jurisdiction:
            raise LegalProvisionStructureError("source archive jurisdiction mismatch")
        if evidence["rights_status"] != "permitted":
            raise PermissionError("source archive rights must be permitted")
        payload = self.archive.read_content(node.source_archive_id)
        source_hash = hashlib.sha256(payload).hexdigest()
        if source_hash != evidence["content_sha256"]:
            raise LegalProvisionStructureError("source archive byte hash mismatch")
        return {
            "jurisdiction_id": jurisdiction, "act_id": act, "version_id": version,
            "node_id": node_id, "parent_node_id": parent, "node_type": node.node_type,
            "label": label, "ordinal": node.ordinal, "citation_fragment": fragment,
            "text": node.text, "text_sha256": hashlib.sha256(node.text.encode("utf-8")).hexdigest(),
            "effective_from": start, "effective_until": end,
            "source_archive_id": node.source_archive_id, "source_sha256": source_hash,
            "source_excerpt": excerpt, "extraction_method": method, "reviewed_by": reviewer,
            "reviewed_at": reviewed.astimezone(timezone.utc).isoformat(),
            "recorded_at": datetime.now(timezone.utc).isoformat(),
        }

    @staticmethod
    def _check_parent_interval(parent: dict[str, Any], child: dict[str, Any]) -> None:
        if parent["effective_from"] > child["effective_from"]:
            raise LegalProvisionStructureError("child starts before its parent")
        parent_end = parent["effective_until"]
        child_end = child["effective_until"]
        if parent_end is not None and (child_end is None or child_end > parent_end):
            raise LegalProvisionStructureError("child interval extends beyond parent interval")

    def add_nodes(self, nodes: Iterable[LegalStructureNode]) -> dict[str, Any]:
        """Atomically register a parent-first batch of structure nodes."""
        prepared = [self._prepare(node) for node in nodes]
        if not prepared:
            raise LegalProvisionStructureError("at least one node is required")
        identities = {
            (item["jurisdiction_id"], item["act_id"], item["version_id"])
            for item in prepared
        }
        if len(identities) != 1:
            raise LegalProvisionStructureError("one batch must target one act version")
        keys = [(x["jurisdiction_id"], x["act_id"], x["version_id"], x["node_id"])
                for x in prepared]
        if len(set(keys)) != len(keys):
            raise LegalProvisionStructureError("duplicate node_id in batch")
        sibling_keys = [(item["parent_node_id"], item["ordinal"]) for item in prepared]
        if len(set(sibling_keys)) != len(sibling_keys):
            raise LegalProvisionStructureError("duplicate sibling ordinal in batch")
        by_key = {item["node_id"]: item for item in prepared}
        now_keys = set(by_key)
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                for item in prepared:
                    if item["parent_node_id"] is None:
                        sibling = db.execute("""
                            SELECT node_id FROM legal_structure_nodes
                            WHERE jurisdiction_id=? AND act_id=? AND version_id=?
                              AND parent_node_id IS NULL AND ordinal=?
                            LIMIT 1
                        """, (item["jurisdiction_id"], item["act_id"], item["version_id"],
                              item["ordinal"])).fetchone()
                    else:
                        sibling = db.execute("""
                            SELECT node_id FROM legal_structure_nodes
                            WHERE jurisdiction_id=? AND act_id=? AND version_id=?
                              AND parent_node_id=? AND ordinal=?
                            LIMIT 1
                        """, (item["jurisdiction_id"], item["act_id"], item["version_id"],
                              item["parent_node_id"], item["ordinal"])).fetchone()
                    if sibling is not None:
                        raise LegalProvisionStructureError("sibling ordinal already exists")
                    parent_id = item["parent_node_id"]
                    if parent_id is None:
                        continue
                    parent = by_key.get(parent_id)
                    if parent is None:
                        row = db.execute("""
                            SELECT * FROM legal_structure_nodes
                            WHERE jurisdiction_id=? AND act_id=? AND version_id=? AND node_id=?
                        """, (item["jurisdiction_id"], item["act_id"], item["version_id"], parent_id)).fetchone()
                        parent = dict(row) if row else None
                    if parent is None:
                        raise LegalProvisionStructureError(f"parent node not found: {parent_id}")
                    if (parent["jurisdiction_id"], parent["act_id"], parent["version_id"]) != (
                        item["jurisdiction_id"], item["act_id"], item["version_id"]
                    ):
                        raise LegalProvisionStructureError("parent must belong to same act and version")
                    self._check_parent_interval(parent, item)
                for item in prepared:
                    db.execute("""
                        INSERT INTO legal_structure_nodes (
                            jurisdiction_id, act_id, version_id, node_id, parent_node_id,
                            node_type, label, ordinal, citation_fragment, text, text_sha256,
                            effective_from, effective_until, source_archive_id, source_sha256,
                            source_excerpt, extraction_method, reviewed_by, reviewed_at, recorded_at
                        ) VALUES (
                            :jurisdiction_id, :act_id, :version_id, :node_id, :parent_node_id,
                            :node_type, :label, :ordinal, :citation_fragment, :text, :text_sha256,
                            :effective_from, :effective_until, :source_archive_id, :source_sha256,
                            :source_excerpt, :extraction_method, :reviewed_by, :reviewed_at, :recorded_at
                        )
                    """, item)
                db.commit()
            except Exception:
                db.rollback()
                raise
        return {
            "inserted_count": len(prepared),
            "act_id": prepared[0]["act_id"],
            "version_id": prepared[0]["version_id"],
            "node_ids": [item["node_id"] for item in prepared],
            "source_bytes_verified": True,
            "structure_complete": False,
            "legal_effect_verified": False,
        }

    def list_nodes(
        self, jurisdiction_id: str, act_id: str, version_id: str
    ) -> list[dict[str, Any]]:
        with self._lock, self._connect() as db:
            rows = db.execute("""
                SELECT * FROM legal_structure_nodes
                WHERE jurisdiction_id=? AND act_id=? AND version_id=?
                ORDER BY parent_node_id, ordinal, node_id
            """, (jurisdiction_id, act_id, version_id)).fetchall()
        return [dict(row) for row in rows]

    def get_node(
        self, jurisdiction_id: str, act_id: str, version_id: str, node_id: str
    ) -> dict[str, Any] | None:
        with self._lock, self._connect() as db:
            row = db.execute("""
                SELECT * FROM legal_structure_nodes
                WHERE jurisdiction_id=? AND act_id=? AND version_id=? AND node_id=?
            """, (jurisdiction_id, act_id, version_id, node_id)).fetchone()
        return dict(row) if row else None

    def structure_status(self) -> dict[str, Any]:
        with self._lock, self._connect() as db:
            row = db.execute("""
                SELECT COUNT(*) AS node_count,
                       COUNT(DISTINCT act_id) AS act_count,
                       COUNT(DISTINCT version_id) AS version_count
                FROM legal_structure_nodes WHERE jurisdiction_id='CZ'
            """).fetchone()
        return {
            "node_count": row["node_count"], "act_count": row["act_count"],
            "version_count": row["version_count"], "structure_complete": False,
            "legal_content_verified": False, "legal_effect_verified": False,
        }
