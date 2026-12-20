"""Audit provision-level temporal snapshot coverage for Czech legal acts.

The audit compares a caller-supplied expected inventory with locally reviewed provision
snapshots. It reports textual/source metadata discrepancies only and never interprets law.
"""
from __future__ import annotations

import hashlib
from datetime import date
from typing import Any, Iterable

from .legal_consolidation import LegalConsolidationEngine
from .legal_raw_archive import LegalRawArchive


class CzechLegalProvisionCoverageAuditError(ValueError):
    """Raised when the expected provision inventory is malformed."""


class CzechLegalProvisionChangeCoverageAuditor:
    """Compare expected provision/version inventory with stored snapshots."""

    def __init__(
        self, archive: LegalRawArchive, consolidation: LegalConsolidationEngine
    ) -> None:
        self.archive = archive
        self.consolidation = consolidation

    @staticmethod
    def _required(value: Any, field: str, limit: int = 500) -> str:
        if not isinstance(value, str) or not value.strip() or len(value) > limit:
            raise CzechLegalProvisionCoverageAuditError(
                f"{field} is required (max {limit} characters)"
            )
        return value.strip()

    @staticmethod
    def _date(value: Any, field: str, optional: bool = False) -> str | None:
        if value is None and optional:
            return None
        if not isinstance(value, str):
            raise CzechLegalProvisionCoverageAuditError(f"{field} must be YYYY-MM-DD")
        try:
            parsed = date.fromisoformat(value)
        except ValueError as exc:
            raise CzechLegalProvisionCoverageAuditError(
                f"{field} must be YYYY-MM-DD"
            ) from exc
        if parsed.isoformat() != value:
            raise CzechLegalProvisionCoverageAuditError(
                f"{field} must use canonical YYYY-MM-DD"
            )
        return value

    @staticmethod
    def _sha(value: Any, field: str) -> str:
        if not isinstance(value, str) or len(value) != 64:
            raise CzechLegalProvisionCoverageAuditError(f"{field} must be a SHA-256 hex digest")
        try:
            int(value, 16)
        except ValueError as exc:
            raise CzechLegalProvisionCoverageAuditError(
                f"{field} must be a SHA-256 hex digest"
            ) from exc
        return value.lower()

    def audit(
        self,
        *,
        act_id: str,
        expected_snapshots: Iterable[dict[str, Any]],
        source_snapshot_id: str,
        source_snapshot_verified: bool = False,
    ) -> dict[str, Any]:
        act = self._required(act_id, "act_id", 200)
        source_id = self._required(source_snapshot_id, "source_snapshot_id")
        if not isinstance(source_snapshot_verified, bool):
            raise CzechLegalProvisionCoverageAuditError(
                "source_snapshot_verified must be boolean"
            )

        expected: dict[tuple[str, str], dict[str, Any]] = {}
        for raw in expected_snapshots:
            if not isinstance(raw, dict):
                raise CzechLegalProvisionCoverageAuditError(
                    "each expected snapshot must be an object"
                )
            provision = self._required(raw.get("provision_id"), "provision_id", 200)
            start = self._date(raw.get("effective_from"), "effective_from")
            end = self._date(raw.get("effective_until"), "effective_until", optional=True)
            if end is not None and end <= start:
                raise CzechLegalProvisionCoverageAuditError(
                    "effective_until must be later than effective_from"
                )
            text_hash = self._sha(raw.get("text_sha256"), "text_sha256")
            source_hash = raw.get("source_sha256")
            if source_hash is not None:
                source_hash = self._sha(source_hash, "source_sha256")
            archive_id = raw.get("source_archive_id")
            if archive_id is not None:
                archive_id = self._required(archive_id, "source_archive_id", 200)
            reviewed = raw.get("metadata_verified", False)
            if not isinstance(reviewed, bool):
                raise CzechLegalProvisionCoverageAuditError(
                    "metadata_verified must be boolean"
                )
            key = (provision, start)
            if key in expected:
                raise CzechLegalProvisionCoverageAuditError(
                    "duplicate provision_id/effective_from in expected inventory"
                )
            expected[key] = {
                "provision_id": provision,
                "effective_from": start,
                "effective_until": end,
                "text_sha256": text_hash,
                "source_sha256": source_hash,
                "source_archive_id": archive_id,
                "metadata_verified": reviewed,
            }

        local_rows = self.consolidation.list_snapshots("CZ", act, "%")
        # list_snapshots requires an exact provision ID, so enumerate expected provisions
        # and supplement with an act-wide query using the documented read-only SQLite API.
        # Avoid direct database access: callers can provide the inventory's provision IDs.
        local_rows = []
        provision_ids = sorted({key[0] for key in expected})
        for provision_id in provision_ids:
            local_rows.extend(self.consolidation.list_snapshots("CZ", act, provision_id))

        local: dict[tuple[str, str], dict[str, Any]] = {}
        for row in local_rows:
            local[(row["provision_id"], row["effective_from"])] = row

        findings: list[dict[str, Any]] = []

        def add(code: str, severity: str, provision: str | None, effective: str | None,
                detail: str) -> None:
            findings.append({
                "code": code, "severity": severity, "provision_id": provision,
                "effective_from": effective, "detail": detail,
            })

        if not source_snapshot_verified:
            add("SOURCE_SNAPSHOT_UNVERIFIED", "warning", None, None,
                "Expected provision inventory has not been independently reviewed.")

        for key, item in expected.items():
            if not item["metadata_verified"]:
                add("EXPECTED_PROVISION_METADATA_UNVERIFIED", "warning", key[0], key[1],
                    "Expected provision/version metadata is not marked reviewed.")
            row = local.get(key)
            if row is None:
                add("PROVISION_VERSION_MISSING", "error", key[0], key[1],
                    "Expected provision snapshot is absent from the local consolidation store.")
                continue
            if row["effective_until"] != item["effective_until"]:
                add("PROVISION_INTERVAL_MISMATCH", "error", key[0], key[1],
                    "Local effective_until differs from the expected inventory.")
            if row["text_sha256"] != item["text_sha256"]:
                add("PROVISION_TEXT_HASH_MISMATCH", "error", key[0], key[1],
                    "Local provision text hash differs from the expected source inventory.")
            if item["source_sha256"] and row["source_sha256"] != item["source_sha256"]:
                add("PROVISION_SOURCE_HASH_MISMATCH", "error", key[0], key[1],
                    "Local archived source hash differs from the expected source inventory.")
            if item["source_archive_id"] and row["source_archive_id"] != item["source_archive_id"]:
                add("PROVISION_SOURCE_ARCHIVE_MISMATCH", "warning", key[0], key[1],
                    "Local source archive identifier differs from the expected inventory.")

        for key, row in local.items():
            if key not in expected:
                add("LOCAL_PROVISION_VERSION_NOT_IN_INVENTORY", "warning", key[0], key[1],
                    "Local provision snapshot is not present in the supplied expected inventory.")

            source = self.archive.get(row["source_archive_id"])
            if source is None:
                add("PROVISION_ARCHIVE_MISSING", "error", row["provision_id"],
                    row["effective_from"], "Snapshot source archive record does not exist.")
                continue
            if source["jurisdiction_id"] != "CZ":
                add("PROVISION_ARCHIVE_JURISDICTION_MISMATCH", "error",
                    row["provision_id"], row["effective_from"],
                    "Snapshot source archive record is not in CZ jurisdiction.")
            if source["rights_status"] != "permitted":
                add("PROVISION_ARCHIVE_RIGHTS_NOT_PERMITTED", "error",
                    row["provision_id"], row["effective_from"],
                    "Snapshot source archive rights are not marked permitted.")
            if source["content_sha256"] != row["source_sha256"]:
                add("PROVISION_ARCHIVE_HASH_METADATA_MISMATCH", "error",
                    row["provision_id"], row["effective_from"],
                    "Snapshot source hash differs from archive metadata.")
            try:
                payload = self.archive.read_content(row["source_archive_id"])
            except (OSError, KeyError, ValueError):
                add("PROVISION_ARCHIVE_BYTES_UNREADABLE", "error",
                    row["provision_id"], row["effective_from"],
                    "Snapshot source archive bytes are unavailable or invalid.")
            else:
                if hashlib.sha256(payload).hexdigest() != row["source_sha256"]:
                    add("PROVISION_ARCHIVE_HASH_MISMATCH", "error",
                        row["provision_id"], row["effective_from"],
                        "Snapshot source bytes do not match the stored source hash.")
            text_digest = hashlib.sha256(row["text"].encode("utf-8")).hexdigest()
            if text_digest != row["text_sha256"]:
                add("PROVISION_TEXT_INTEGRITY_FAILURE", "error",
                    row["provision_id"], row["effective_from"],
                    "Stored provision text does not match its SHA-256 digest.")

        # Timeline checks per provision, across both expected and local inventories.
        for provision in sorted({key[0] for key in expected} | {key[0] for key in local}):
            expected_timeline = sorted(
                (item for item in expected.values() if item["provision_id"] == provision),
                key=lambda item: item["effective_from"],
            )
            local_timeline = sorted(
                (row for row in local.values() if row["provision_id"] == provision),
                key=lambda row: row["effective_from"],
            )
            for label, timeline in (("EXPECTED", expected_timeline), ("LOCAL", local_timeline)):
                for previous, current in zip(timeline, timeline[1:]):
                    end = previous["effective_until"]
                    start = current["effective_from"]
                    if end is None or end > start:
                        add(f"{label}_PROVISION_INTERVAL_OVERLAP", "error",
                            provision, start,
                            "Previous provision snapshot overlaps the next snapshot.")
                    elif end < start:
                        add(f"{label}_PROVISION_TIMELINE_GAP", "warning",
                            provision, start,
                            f"Uncovered timeline interval from {end} to {start}.")

        errors = sum(item["severity"] == "error" for item in findings)
        warnings = sum(item["severity"] == "warning" for item in findings)
        return {
            "jurisdiction_id": "CZ",
            "act_id": act,
            "source_snapshot_id": source_id,
            "source_snapshot_verified": source_snapshot_verified,
            "expected_snapshot_count": len(expected),
            "local_snapshot_count": len(local),
            "matched_snapshot_count": len(set(expected) & set(local)),
            "missing_snapshot_count": len(set(expected) - set(local)),
            "extra_snapshot_count": len(set(local) - set(expected)),
            "error_count": errors,
            "warning_count": warnings,
            "findings": findings,
            "provision_metadata_complete_against_inventory": errors == 0 and warnings == 0,
            "exact_text_changes_semantically_interpreted": False,
            "legal_effect_verified": False,
            "full_act_completeness_verified": False,
            "legal_database_complete": False,
            "registration_performed": False,
        }
