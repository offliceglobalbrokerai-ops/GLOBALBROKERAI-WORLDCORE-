"""Controlled importer for normalized e-Sbírka structural JSON snapshots.

This is deliberately not a live API parser. It accepts a versioned, normalized envelope,
requires human review, and preserves source fragment identifiers without deriving legal meaning.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from .czech_legal_provision_structure import (
    CzechLegalProvisionStructureRegistry,
    LegalStructureNode,
)
from .legal_raw_archive import LegalRawArchive


class CzechLegalStructureImportError(ValueError):
    """Invalid source envelope or unsafe structure import."""


@dataclass(frozen=True)
class CzechLegalStructureImportReview:
    reviewed_by: str
    reviewed_at: str
    source_schema_id: str
    source_schema_version: str
    source_snapshot_id: str
    approved: bool


class CzechLegalStructureImporter:
    SCHEMA_ID = "GLOBALBROKERAI-CZ-STRUCTURE-IMPORT"
    SCHEMA_VERSION = "1.0.0"
    MAX_NODES = 100_000
    MAX_ENVELOPE_BYTES = 50 * 1024 * 1024

    def __init__(
        self,
        archive: LegalRawArchive,
        registry: CzechLegalProvisionStructureRegistry,
    ) -> None:
        self.archive = archive
        self.registry = registry

    @staticmethod
    def _required(value: Any, field: str, limit: int = 500) -> str:
        if not isinstance(value, str) or not value.strip() or len(value) > limit:
            raise CzechLegalStructureImportError(f"{field} is required")
        return value.strip()

    @staticmethod
    def _iso_date(value: Any, field: str, optional: bool = False) -> str | None:
        from datetime import date
        if value is None and optional:
            return None
        if not isinstance(value, str):
            raise CzechLegalStructureImportError(f"{field} must be YYYY-MM-DD")
        try:
            parsed = date.fromisoformat(value)
        except ValueError as exc:
            raise CzechLegalStructureImportError(f"{field} must be YYYY-MM-DD") from exc
        if parsed.isoformat() != value:
            raise CzechLegalStructureImportError(f"{field} must be canonical YYYY-MM-DD")
        return value

    def _review(self, review: CzechLegalStructureImportReview) -> None:
        if not isinstance(review, CzechLegalStructureImportReview):
            raise CzechLegalStructureImportError("explicit import review is required")
        if review.approved is not True:
            raise CzechLegalStructureImportError("structure import has not been approved")
        if review.source_schema_id != self.SCHEMA_ID:
            raise CzechLegalStructureImportError("source schema ID mismatch")
        if review.source_schema_version != self.SCHEMA_VERSION:
            raise CzechLegalStructureImportError("unsupported source schema version")
        self._required(review.reviewed_by, "reviewed_by")
        self._required(review.source_snapshot_id, "source_snapshot_id")
        try:
            timestamp = datetime.fromisoformat(review.reviewed_at.replace("Z", "+00:00"))
        except (ValueError, AttributeError) as exc:
            raise CzechLegalStructureImportError("reviewed_at must be timezone-aware ISO-8601") from exc
        if timestamp.tzinfo is None or timestamp > datetime.now(timezone.utc):
            raise CzechLegalStructureImportError("reviewed_at must be a past or present timezone-aware timestamp")

    def import_json(
        self,
        raw_json: bytes,
        *,
        source_archive_id: str,
        review: CzechLegalStructureImportReview,
    ) -> dict[str, Any]:
        self._review(review)
        if not isinstance(raw_json, bytes) or not raw_json or len(raw_json) > self.MAX_ENVELOPE_BYTES:
            raise CzechLegalStructureImportError("source JSON must be non-empty bytes within size limit")
        archive_record = self.archive.get(source_archive_id)
        if archive_record is None:
            raise CzechLegalStructureImportError("source archive record not found")
        if archive_record["jurisdiction_id"] != "CZ":
            raise CzechLegalStructureImportError("source archive must belong to CZ")
        archived_bytes = self.archive.read_content(source_archive_id)
        source_hash = hashlib.sha256(raw_json).hexdigest()
        if archived_bytes != raw_json or archive_record["content_sha256"] != source_hash:
            raise CzechLegalStructureImportError("input bytes do not exactly match archived source")
        try:
            envelope = json.loads(raw_json.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise CzechLegalStructureImportError("input must be valid UTF-8 JSON") from exc
        if not isinstance(envelope, dict):
            raise CzechLegalStructureImportError("top-level JSON value must be an object")
        if envelope.get("schema_id") != self.SCHEMA_ID:
            raise CzechLegalStructureImportError("schema_id mismatch")
        if envelope.get("schema_version") != self.SCHEMA_VERSION:
            raise CzechLegalStructureImportError("unsupported schema_version")
        if envelope.get("jurisdiction_id") != "CZ":
            raise CzechLegalStructureImportError("jurisdiction_id must be CZ")
        act_id = self._required(envelope.get("act_id"), "act_id", 200)
        version_id = self._required(envelope.get("version_id"), "version_id", 200)
        effective_from = self._iso_date(envelope.get("effective_from"), "effective_from")
        effective_until = self._iso_date(envelope.get("effective_until"), "effective_until", True)
        if effective_until is not None and effective_until <= effective_from:
            raise CzechLegalStructureImportError("effective_until must be later than effective_from")
        records = envelope.get("nodes")
        if not isinstance(records, list) or not records or len(records) > self.MAX_NODES:
            raise CzechLegalStructureImportError("nodes must be a non-empty bounded array")

        normalized: dict[str, dict[str, Any]] = {}
        for record in records:
            if not isinstance(record, dict):
                raise CzechLegalStructureImportError("each node must be an object")
            node_id = self._required(record.get("node_id"), "node_id", 200)
            if node_id in normalized:
                raise CzechLegalStructureImportError("duplicate node_id")
            node_start = self._iso_date(record.get("effective_from", effective_from), "node.effective_from")
            node_end = self._iso_date(record.get("effective_until", effective_until), "node.effective_until", True)
            if node_end is not None and node_end <= node_start:
                raise CzechLegalStructureImportError("node effective_until must be later than effective_from")
            if node_start < effective_from or (effective_until is not None and
                    (node_end is None or node_end > effective_until)):
                raise CzechLegalStructureImportError("node interval must be contained in version interval")
            node_type = self._required(record.get("node_type"), "node_type", 100)
            label = self._required(record.get("label"), "label", 500)
            ordinal = record.get("ordinal")
            if isinstance(ordinal, bool) or not isinstance(ordinal, int) or ordinal < 0:
                raise CzechLegalStructureImportError("node ordinal must be a non-negative integer")
            text = record.get("text", "")
            if not isinstance(text, str) or len(text) > 2_000_000:
                raise CzechLegalStructureImportError("node text must be a string within size limit")
            parent_id = record.get("parent_node_id")
            if parent_id is not None:
                parent_id = self._required(parent_id, "parent_node_id", 200)
            excerpt = self._required(record.get("source_excerpt"), "source_excerpt", 10000)
            fragment = record.get("citation_fragment")
            if fragment is not None:
                fragment = self._required(fragment, "citation_fragment", 1000)
            normalized[node_id] = {
                "node_id": node_id, "parent_node_id": parent_id, "node_type": node_type,
                "label": label, "ordinal": ordinal, "text": text,
                "effective_from": node_start, "effective_until": node_end,
                "source_excerpt": excerpt, "citation_fragment": fragment,
            }

        # Validate graph, parent intervals and sibling order before any database write.
        state: dict[str, int] = {}
        ordered: list[dict[str, Any]] = []
        def visit(node_id: str) -> None:
            mark = state.get(node_id, 0)
            if mark == 1:
                raise CzechLegalStructureImportError("cyclic parent relationship")
            if mark == 2:
                return
            state[node_id] = 1
            item = normalized[node_id]
            parent_id = item["parent_node_id"]
            if parent_id is not None:
                if parent_id not in normalized:
                    raise CzechLegalStructureImportError(f"missing parent node: {parent_id}")
                parent = normalized[parent_id]
                if parent["effective_from"] > item["effective_from"]:
                    raise CzechLegalStructureImportError("child starts before parent")
                if parent["effective_until"] is not None and (
                    item["effective_until"] is None or
                    item["effective_until"] > parent["effective_until"]
                ):
                    raise CzechLegalStructureImportError("child interval extends beyond parent")
                visit(parent_id)
            state[node_id] = 2
            ordered.append(item)

        for node_id in normalized:
            visit(node_id)
        sibling_ordinals: set[tuple[str | None, int]] = set()
        for item in normalized.values():
            key = (item["parent_node_id"], item["ordinal"])
            if key in sibling_ordinals:
                raise CzechLegalStructureImportError("duplicate sibling ordinal")
            sibling_ordinals.add(key)

        reviewed_at = datetime.fromisoformat(review.reviewed_at.replace("Z", "+00:00")).astimezone(timezone.utc).isoformat()
        nodes = [
            LegalStructureNode(
                jurisdiction_id="CZ", act_id=act_id, version_id=version_id,
                node_id=item["node_id"], parent_node_id=item["parent_node_id"],
                node_type=item["node_type"], label=item["label"], ordinal=item["ordinal"],
                effective_from=item["effective_from"], effective_until=item["effective_until"],
                source_archive_id=source_archive_id, source_excerpt=item["source_excerpt"],
                extraction_method=f"normalized-json:{self.SCHEMA_ID}:{self.SCHEMA_VERSION}",
                reviewed_by=review.reviewed_by, reviewed_at=reviewed_at,
                text=item["text"], citation_fragment=item["citation_fragment"],
            )
            for item in ordered
        ]
        result = self.registry.add_nodes(nodes)
        return {
            "status": "imported",
            "jurisdiction_id": "CZ",
            "act_id": act_id,
            "version_id": version_id,
            "source_snapshot_id": review.source_snapshot_id,
            "source_archive_id": source_archive_id,
            "source_sha256": source_hash,
            "schema_id": self.SCHEMA_ID,
            "schema_version": self.SCHEMA_VERSION,
            "node_count": result["inserted_count"],
            "node_ids": result["node_ids"],
            "source_bytes_verified": True,
            "human_review_approved": True,
            "api_schema_live_compatibility_verified": False,
            "legal_effect_verified": False,
            "version_completeness_verified": False,
        }
