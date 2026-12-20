"""Evidence-oriented fidelity audit for imported Czech legal structures.

Compares an independently supplied expected normalized snapshot with the
append-only structure registry. It reports differences; it never repairs data
or certifies legal completeness or legal effect.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any


class CzechLegalStructureFidelityAuditError(ValueError):
    """Invalid expected snapshot or audit request."""


class CzechLegalStructureFidelityAuditor:
    SCHEMA_ID = "GLOBALBROKERAI-CZ-STRUCTURE-IMPORT"
    SCHEMA_VERSION = "1.0.0"
    MAX_SNAPSHOT_BYTES = 50 * 1024 * 1024
    MAX_NODES = 100_000
    COMPARED_FIELDS = (
        "parent_node_id", "node_type", "label", "ordinal", "text",
        "effective_from", "effective_until", "citation_fragment",
    )

    def __init__(self, registry: Any) -> None:
        self.registry = registry

    @staticmethod
    def _required(value: Any, field: str, limit: int = 500) -> str:
        if not isinstance(value, str) or not value.strip() or len(value) > limit:
            raise CzechLegalStructureFidelityAuditError(f"{field} is required")
        return value.strip()

    def audit_json(
        self, expected_json: bytes, *, jurisdiction_id: str = "CZ",
        act_id: str | None = None, version_id: str | None = None,
    ) -> dict[str, Any]:
        if not isinstance(expected_json, bytes) or not expected_json or len(expected_json) > self.MAX_SNAPSHOT_BYTES:
            raise CzechLegalStructureFidelityAuditError("expected snapshot must be non-empty bounded bytes")
        if jurisdiction_id != "CZ":
            raise CzechLegalStructureFidelityAuditError("this auditor is restricted to CZ")
        try:
            envelope = json.loads(expected_json.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise CzechLegalStructureFidelityAuditError("expected snapshot must be UTF-8 JSON") from exc
        if not isinstance(envelope, dict):
            raise CzechLegalStructureFidelityAuditError("expected snapshot must be a JSON object")
        if envelope.get("schema_id") != self.SCHEMA_ID or envelope.get("schema_version") != self.SCHEMA_VERSION:
            raise CzechLegalStructureFidelityAuditError("unsupported normalized snapshot schema")
        if envelope.get("jurisdiction_id") != jurisdiction_id:
            raise CzechLegalStructureFidelityAuditError("snapshot jurisdiction mismatch")
        resolved_act = self._required(act_id or envelope.get("act_id"), "act_id", 200)
        resolved_version = self._required(version_id or envelope.get("version_id"), "version_id", 200)
        if envelope.get("act_id") != resolved_act or envelope.get("version_id") != resolved_version:
            raise CzechLegalStructureFidelityAuditError("requested act/version does not match snapshot")
        expected_nodes = envelope.get("nodes")
        if not isinstance(expected_nodes, list) or not expected_nodes or len(expected_nodes) > self.MAX_NODES:
            raise CzechLegalStructureFidelityAuditError("snapshot nodes must be a non-empty bounded array")
        expected: dict[str, dict[str, Any]] = {}
        for item in expected_nodes:
            if not isinstance(item, dict):
                raise CzechLegalStructureFidelityAuditError("each expected node must be an object")
            node_id = self._required(item.get("node_id"), "node_id", 200)
            if node_id in expected:
                raise CzechLegalStructureFidelityAuditError("duplicate expected node_id")
            expected[node_id] = item

        actual_rows = self.registry.list_nodes(jurisdiction_id, resolved_act, resolved_version)
        actual: dict[str, dict[str, Any]] = {}
        for row in actual_rows:
            node_id = row.get("node_id")
            if not isinstance(node_id, str) or node_id in actual:
                raise CzechLegalStructureFidelityAuditError("registry returned invalid or duplicate node IDs")
            actual[node_id] = row

        missing_ids = sorted(set(expected) - set(actual))
        extra_ids = sorted(set(actual) - set(expected))
        differences: list[dict[str, Any]] = []
        for node_id in sorted(set(expected) & set(actual)):
            source = expected[node_id]
            stored = actual[node_id]
            for field in self.COMPARED_FIELDS:
                expected_value = source.get(field)
                if field == "parent_node_id" and expected_value is None:
                    expected_value = None
                if stored.get(field) != expected_value:
                    differences.append({
                        "node_id": node_id,
                        "field": field,
                        "expected_sha256": hashlib.sha256(
                            json.dumps(expected_value, ensure_ascii=False, sort_keys=True).encode("utf-8")
                        ).hexdigest(),
                        "actual_sha256": hashlib.sha256(
                            json.dumps(stored.get(field), ensure_ascii=False, sort_keys=True).encode("utf-8")
                        ).hexdigest(),
                    })
            expected_text_hash = hashlib.sha256(str(source.get("text", "")).encode("utf-8")).hexdigest()
            if stored.get("text_sha256") != expected_text_hash:
                if not any(d["node_id"] == node_id and d["field"] == "text" for d in differences):
                    differences.append({
                        "node_id": node_id, "field": "text_sha256",
                        "expected_sha256": expected_text_hash,
                        "actual_sha256": stored.get("text_sha256"),
                    })

        expected_siblings: dict[str | None, list[str]] = {}
        actual_siblings: dict[str | None, list[str]] = {}
        for item in expected_nodes:
            expected_siblings.setdefault(item.get("parent_node_id"), []).append(item["node_id"])
        for row in actual_rows:
            actual_siblings.setdefault(row.get("parent_node_id"), []).append(row["node_id"])
        order_mismatch: list[str] = []
        for parent_id in set(expected_siblings) | set(actual_siblings):
            expected_group = expected_siblings.get(parent_id, [])
            actual_group = actual_siblings.get(parent_id, [])
            if expected_group != actual_group:
                order_mismatch.extend(sorted(set(expected_group) | set(actual_group)))
        order_mismatch = sorted(set(order_mismatch))
        issue_count = len(missing_ids) + len(extra_ids) + len(differences)
        return {
            "status": "match" if issue_count == 0 and not order_mismatch else "mismatch",
            "jurisdiction_id": jurisdiction_id,
            "act_id": resolved_act,
            "version_id": resolved_version,
            "expected_snapshot_sha256": hashlib.sha256(expected_json).hexdigest(),
            "expected_node_count": len(expected),
            "actual_node_count": len(actual),
            "missing_node_ids": missing_ids,
            "extra_node_ids": extra_ids,
            "field_differences": differences,
            "order_mismatch_node_ids": order_mismatch,
            "issue_count": issue_count + len(order_mismatch),
            "source_archive_hashes_verified_by_audit": False,
            "structure_complete": False,
            "legal_content_verified": False,
            "legal_effect_verified": False,
        }
