"""Audit Czech amendment-to-act, provision and transitional metadata coverage.

All expected amendment facts are caller-supplied source metadata. This module compares records;
it does not fetch, infer, register, or certify legal relationships.
"""
from __future__ import annotations

from datetime import date
from typing import Any, Iterable

from .legal_amendment_graph import LegalAmendmentGraph
from .legal_raw_archive import LegalRawArchive
from .legal_transitional_provisions import LegalTransitionalProvisionEngine


class CzechLegalAmendmentAuditError(ValueError):
    """Raised when an expected amendment record is malformed."""


class CzechLegalAmendmentCoverageAuditor:
    """Compare expected amendment relations with graph and transition registers."""

    def __init__(
        self,
        archive: LegalRawArchive,
        amendment_graph: LegalAmendmentGraph,
        transitional_engine: LegalTransitionalProvisionEngine,
    ) -> None:
        self.archive = archive
        self.amendment_graph = amendment_graph
        self.transitional_engine = transitional_engine

    @staticmethod
    def _required(value: Any, field: str, limit: int = 500) -> str:
        if not isinstance(value, str) or not value.strip() or len(value) > limit:
            raise CzechLegalAmendmentAuditError(f"{field} is required (max {limit} characters)")
        return value.strip()

    @staticmethod
    def _date(value: Any, field: str) -> str:
        if not isinstance(value, str):
            raise CzechLegalAmendmentAuditError(f"{field} must be YYYY-MM-DD")
        try:
            parsed = date.fromisoformat(value)
        except ValueError as exc:
            raise CzechLegalAmendmentAuditError(f"{field} must be YYYY-MM-DD") from exc
        if parsed.isoformat() != value:
            raise CzechLegalAmendmentAuditError(f"{field} must use YYYY-MM-DD")
        return value

    def audit(
        self,
        *,
        target_act_id: str,
        expected_amendments: Iterable[dict[str, Any]],
        source_snapshot_id: str,
        source_snapshot_verified: bool = False,
    ) -> dict[str, Any]:
        target = self._required(target_act_id, "target_act_id", 200)
        snapshot = self._required(source_snapshot_id, "source_snapshot_id")
        if not isinstance(source_snapshot_verified, bool):
            raise CzechLegalAmendmentAuditError("source_snapshot_verified must be boolean")

        expected: dict[tuple[str, str, str], dict[str, Any]] = {}
        for raw in expected_amendments:
            if not isinstance(raw, dict):
                raise CzechLegalAmendmentAuditError("each expected amendment must be an object")
            amending = self._required(raw.get("amending_act_id"), "amending_act_id", 200)
            amended = self._required(raw.get("amended_act_id"), "amended_act_id", 200)
            if amended != target:
                raise CzechLegalAmendmentAuditError(
                    "every expected amendment must target target_act_id"
                )
            relation = self._required(raw.get("relation_type"), "relation_type", 100)
            published = self._date(raw.get("published_on"), "published_on")
            effective = self._date(raw.get("effective_from"), "effective_from")
            provision_refs = raw.get("provision_references", [])
            if not isinstance(provision_refs, list) or any(
                not isinstance(item, str) or not item.strip() or len(item) > 500
                for item in provision_refs
            ):
                raise CzechLegalAmendmentAuditError(
                    "provision_references must be a list of non-empty strings"
                )
            if len(set(provision_refs)) != len(provision_refs):
                raise CzechLegalAmendmentAuditError("duplicate provision reference")
            transition_ids = raw.get("expected_transition_provision_ids", [])
            if not isinstance(transition_ids, list) or any(
                not isinstance(item, str) or not item.strip() or len(item) > 200
                for item in transition_ids
            ):
                raise CzechLegalAmendmentAuditError(
                    "expected_transition_provision_ids must be a list of identifiers"
                )
            if len(set(transition_ids)) != len(transition_ids):
                raise CzechLegalAmendmentAuditError("duplicate transition provision identifier")
            metadata_verified = raw.get("metadata_verified", False)
            if not isinstance(metadata_verified, bool):
                raise CzechLegalAmendmentAuditError("metadata_verified must be boolean")
            key = (amending, amended, relation)
            if key in expected:
                raise CzechLegalAmendmentAuditError("duplicate expected amendment relation")
            expected[key] = {
                "amending_act_id": amending,
                "amended_act_id": amended,
                "relation_type": relation,
                "published_on": published,
                "effective_from": effective,
                "provision_references": provision_refs,
                "expected_transition_provision_ids": transition_ids,
                "metadata_verified": metadata_verified,
            }

        actual = self.amendment_graph.incoming("CZ", target)
        actual_by_key: dict[tuple[str, str, str], list[dict[str, Any]]] = {}
        for edge in actual:
            key = (edge["amending_act_id"], edge["amended_act_id"], edge["relation_type"])
            actual_by_key.setdefault(key, []).append(edge)

        findings: list[dict[str, Any]] = []

        def add(code: str, severity: str, relation: str | None, detail: str) -> None:
            findings.append({
                "code": code, "severity": severity,
                "amendment_relation": relation, "detail": detail,
            })

        if not source_snapshot_verified:
            add("SOURCE_SNAPSHOT_UNVERIFIED", "warning", None,
                "The source snapshot has not been independently reviewed.")
        for key, item in expected.items():
            label = f"{key[0]} -> {key[1]} ({key[2]})"
            if not item["metadata_verified"]:
                add("AMENDMENT_METADATA_UNVERIFIED", "warning", label,
                    "Expected amendment metadata is not marked reviewed.")
            matches = actual_by_key.get(key, [])
            if not matches:
                add("AMENDMENT_EDGE_MISSING", "error", label,
                    "Expected amendment relationship is absent from the local graph.")
                edges: list[dict[str, Any]] = []
            else:
                edges = matches
            if len(edges) > 1:
                add("DUPLICATE_LOCAL_AMENDMENT_EDGES", "warning", label,
                    "More than one local edge represents this expected relationship.")
            matching_dates = [
                edge for edge in edges
                if edge["published_on"] == item["published_on"]
                and edge["effective_from"] == item["effective_from"]
            ]
            if edges and not matching_dates:
                add("AMENDMENT_DATE_MISMATCH", "error", label,
                    "Local publication/effective dates differ from source metadata.")
            for edge in edges:
                source = self.archive.get(edge["source_archive_id"])
                if source is None:
                    add("AMENDMENT_EVIDENCE_MISSING", "error", label,
                        "Local amendment edge references a missing archive record.")
                    continue
                if source["jurisdiction_id"] != "CZ":
                    add("AMENDMENT_EVIDENCE_JURISDICTION_MISMATCH", "error", label,
                        "Amendment evidence is not archived under CZ.")
                if source["rights_status"] != "permitted":
                    add("AMENDMENT_EVIDENCE_RIGHTS_NOT_PERMITTED", "error", label,
                        "Amendment evidence rights are not marked permitted.")
                if source["content_sha256"] != edge["source_sha256"]:
                    add("AMENDMENT_EVIDENCE_HASH_METADATA_MISMATCH", "error", label,
                        "Archive metadata hash differs from the edge evidence hash.")
                else:
                    try:
                        payload = self.archive.read_content(edge["source_archive_id"])
                    except (OSError, KeyError, ValueError):
                        add("AMENDMENT_EVIDENCE_BYTES_UNREADABLE", "error", label,
                            "Amendment evidence bytes are missing or fail integrity checks.")
                    else:
                        import hashlib
                        if hashlib.sha256(payload).hexdigest() != edge["source_sha256"]:
                            add("AMENDMENT_EVIDENCE_HASH_MISMATCH", "error", label,
                                "Amendment evidence bytes do not match the recorded hash.")

                expected_refs = set(item["provision_references"])
                if expected_refs:
                    actual_ref = edge.get("provision_reference")
                    if actual_ref not in expected_refs:
                        add("AMENDED_PROVISION_LINK_MISSING", "error", label,
                            "The graph edge does not identify one of the expected provision references.")

            # A single graph edge stores one provision_reference; require explicit
            # coverage of every expected reference across the local edge set.
            if item["provision_references"]:
                represented = {
                    edge.get("provision_reference") for edge in edges
                    if edge.get("provision_reference")
                }
                for reference in sorted(set(item["provision_references"]) - represented):
                    add("EXPECTED_PROVISION_REFERENCE_MISSING", "error", label,
                        f"Expected provision reference {reference} has no local amendment edge.")

            if item["expected_transition_provision_ids"]:
                local_transitions = self.transitional_engine.list_for_act(
                    "CZ", item["amending_act_id"]
                )
                local_ids = {row["record_id"] for row in local_transitions}
                for record_id in item["expected_transition_provision_ids"]:
                    if record_id not in local_ids:
                        add("TRANSITIONAL_PROVISION_RECORD_MISSING", "error", label,
                            f"Expected transition record {record_id} is not registered under the amending act.")
                for row in local_transitions:
                    if row["record_id"] not in item["expected_transition_provision_ids"]:
                        continue
                    source = self.archive.get(row["source_archive_id"])
                    if (
                        source is None
                        or source["jurisdiction_id"] != "CZ"
                        or source["rights_status"] != "permitted"
                        or source["content_sha256"] != row["source_sha256"]
                    ):
                        add("TRANSITIONAL_PROVISION_SOURCE_INVALID", "error", label,
                            f"Transition record {row['record_id']} has missing, unpermitted or mismatched source metadata.")

        extra_keys = sorted(set(actual_by_key) - set(expected))
        for key in extra_keys:
            add("LOCAL_AMENDMENT_NOT_IN_SOURCE_SNAPSHOT", "warning",
                f"{key[0]} -> {key[1]} ({key[2]})",
                "Local amendment edge is absent from the supplied source snapshot.")

        errors = sum(item["severity"] == "error" for item in findings)
        warnings = sum(item["severity"] == "warning" for item in findings)
        return {
            "jurisdiction_id": "CZ",
            "target_act_id": target,
            "source_snapshot_id": snapshot,
            "source_snapshot_verified": source_snapshot_verified,
            "expected_amendment_count": len(expected),
            "local_incoming_edge_count": len(actual),
            "matched_amendment_count": sum(1 for key in expected if actual_by_key.get(key)),
            "error_count": errors,
            "warning_count": warnings,
            "findings": findings,
            "amendment_metadata_complete_against_snapshot": errors == 0 and warnings == 0,
            "paragraph_relationships_verified": False,
            "transitional_legal_effect_verified": False,
            "legal_database_complete": False,
            "registration_performed": False,
        }
