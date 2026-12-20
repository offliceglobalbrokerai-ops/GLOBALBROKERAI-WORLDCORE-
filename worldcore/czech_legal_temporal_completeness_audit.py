"""Audit completeness of Czech legal temporal-version metadata.

The auditor compares caller-supplied official-source metadata with local temporal records.
It never fetches data, registers versions, reconstructs legal text, or certifies legal validity.
Intervals follow [effective_from, effective_until); future versions are included.
"""
from __future__ import annotations

import hashlib
from datetime import date
from typing import Any, Iterable

from .czech_legal_artifact_verification import CzechLegalArtifactVerifier
from .legal_raw_archive import LegalRawArchive
from .legal_temporal_version import LegalTemporalVersionEngine


class CzechLegalTemporalAuditError(ValueError):
    """Raised when supplied source metadata is structurally invalid."""


class CzechLegalTemporalCompletenessAuditor:
    """Compare expected source timeline with locally registered Czech versions."""

    def __init__(
        self,
        archive: LegalRawArchive,
        artifact_verifier: CzechLegalArtifactVerifier,
        temporal_engine: LegalTemporalVersionEngine,
    ) -> None:
        self.archive = archive
        self.artifact_verifier = artifact_verifier
        self.temporal_engine = temporal_engine

    @staticmethod
    def _date(value: Any, field: str, *, optional: bool = False) -> str | None:
        if value is None and optional:
            return None
        if not isinstance(value, str):
            raise CzechLegalTemporalAuditError(f"{field} must be YYYY-MM-DD")
        try:
            parsed = date.fromisoformat(value)
        except ValueError as exc:
            raise CzechLegalTemporalAuditError(f"{field} must be YYYY-MM-DD") from exc
        if parsed.isoformat() != value:
            raise CzechLegalTemporalAuditError(f"{field} must use canonical YYYY-MM-DD")
        return value

    @staticmethod
    def _required_text(value: Any, field: str, max_length: int = 2000) -> str:
        if not isinstance(value, str) or not value.strip() or len(value) > max_length:
            raise CzechLegalTemporalAuditError(f"{field} is required (max {max_length} characters)")
        return value.strip()

    def audit(
        self,
        *,
        act_id: str,
        expected_versions: Iterable[dict[str, Any]],
        scope_id: str = "ACT",
        source_snapshot_id: str,
        source_snapshot_verified: bool = False,
    ) -> dict[str, Any]:
        act_id = self._required_text(act_id, "act_id", 200)
        scope_id = self._required_text(scope_id, "scope_id", 200)
        snapshot_id = self._required_text(source_snapshot_id, "source_snapshot_id", 500)
        if not isinstance(source_snapshot_verified, bool):
            raise CzechLegalTemporalAuditError("source_snapshot_verified must be boolean")

        expected: dict[str, dict[str, Any]] = {}
        for raw in expected_versions:
            if not isinstance(raw, dict):
                raise CzechLegalTemporalAuditError("each expected version must be an object")
            version_id = self._required_text(raw.get("version_id"), "version_id", 200)
            if version_id in expected:
                raise CzechLegalTemporalAuditError(f"duplicate expected version_id: {version_id}")
            start = self._date(raw.get("effective_from"), "effective_from")
            end = self._date(raw.get("effective_until"), "effective_until", optional=True)
            published = self._date(raw.get("published_on"), "published_on")
            if end is not None and end <= start:
                raise CzechLegalTemporalAuditError(
                    f"expected interval for {version_id} has non-positive duration"
                )
            source_ref = self._required_text(raw.get("source_reference"), "source_reference")
            metadata_verified = raw.get("metadata_verified", False)
            if not isinstance(metadata_verified, bool):
                raise CzechLegalTemporalAuditError("metadata_verified must be boolean")
            expected[version_id] = {
                "version_id": version_id,
                "effective_from": start,
                "effective_until": end,
                "published_on": published,
                "source_reference": source_ref,
                "metadata_verified": metadata_verified,
                "kind": raw.get("kind"),
            }

        local_rows = self.temporal_engine.list_versions("CZ", act_id, scope_id)
        local = {row["version_id"]: row for row in local_rows}
        issues: list[dict[str, Any]] = []

        def issue(code: str, severity: str, version_id: str | None, detail: str) -> None:
            issues.append({
                "code": code, "severity": severity, "version_id": version_id, "detail": detail
            })

        if not source_snapshot_verified:
            issue("SOURCE_SNAPSHOT_UNVERIFIED", "warning", None,
                  "Source snapshot provenance has not been independently verified.")
        for item in expected.values():
            if not item["metadata_verified"]:
                issue("SOURCE_VERSION_METADATA_UNVERIFIED", "warning", item["version_id"],
                      "Expected version metadata is not marked as reviewed/verified.")

        expected_order = sorted(expected.values(), key=lambda x: (x["effective_from"], x["version_id"]))
        for previous, current in zip(expected_order, expected_order[1:]):
            previous_end = previous["effective_until"]
            current_start = current["effective_from"]
            if previous_end is None:
                issue("EXPECTED_INTERVAL_OVERLAP", "error", current["version_id"],
                      f"Expected version {previous['version_id']} has no end before the next version.")
            elif previous_end > current_start:
                issue("EXPECTED_INTERVAL_OVERLAP", "error", current["version_id"],
                      f"Expected version {previous['version_id']} ends after {current_start}.")
            elif previous_end < current_start:
                issue("EXPECTED_INTERVAL_GAP", "warning", current["version_id"],
                      f"Expected timeline gap from {previous_end} to {current_start}.")

        missing = sorted(set(expected) - set(local))
        extra = sorted(set(local) - set(expected))
        for version_id in missing:
            issue("LOCAL_VERSION_MISSING", "error", version_id,
                  "Version appears in source metadata but is not registered locally.")
        for version_id in extra:
            issue("LOCAL_VERSION_NOT_IN_SOURCE_SNAPSHOT", "warning", version_id,
                  "Local version is absent from the supplied source snapshot.")

        for version_id in sorted(set(expected) & set(local)):
            source = expected[version_id]
            row = local[version_id]
            if row["effective_from"] != source["effective_from"] or row["effective_until"] != source["effective_until"]:
                issue("INTERVAL_MISMATCH", "error", version_id,
                      "Local effective interval differs from the expected source interval.")
            if row["published_on"] != source["published_on"]:
                issue("PUBLICATION_DATE_MISMATCH", "error", version_id,
                      "Local publication date differs from the expected source metadata.")
            if row["source_reference"] != source["source_reference"]:
                issue("SOURCE_REFERENCE_MISMATCH", "warning", version_id,
                      "Local source reference differs from the supplied source reference.")

        # Validate all local records independently, including unexpected local versions.
        for version_id, row in local.items():
            archive_id = row["archive_id"]
            archived = self.archive.get(archive_id)
            if archived is None:
                issue("ARCHIVE_RECORD_MISSING", "error", version_id,
                      "The local temporal record references no archive metadata.")
                continue
            if archived["jurisdiction_id"] != "CZ":
                issue("ARCHIVE_JURISDICTION_MISMATCH", "error", version_id,
                      "Archived artifact does not belong to CZ.")
            if archived["rights_status"] != "permitted":
                issue("ARCHIVE_RIGHTS_NOT_PERMITTED", "error", version_id,
                      "Archive rights are not marked permitted.")
            try:
                payload = self.archive.read_content(archive_id)
                digest = hashlib.sha256(payload).hexdigest()
                if digest != archived["content_sha256"] or digest != row["text_sha256"]:
                    issue("ARCHIVE_HASH_MISMATCH", "error", version_id,
                          "Archived bytes do not match archive and temporal-record hashes.")
            except (OSError, KeyError):
                issue("ARCHIVE_BYTES_UNREADABLE", "error", version_id,
                      "Archived bytes are missing or failed integrity verification.")
            review = self.artifact_verifier.get_review(archive_id)
            if review is None:
                issue("BINDING_ARTIFACT_REVIEW_MISSING", "error", version_id,
                      "No human-reviewed artifact classification exists.")
            else:
                if review["classification"] != "promulgated_binding_pdf":
                    issue("ARTIFACT_NOT_CLASSIFIED_AS_PROMULGATED_BINDING_PDF", "error",
                          version_id, "Artifact review does not classify this source as a promulgated binding PDF.")
                if review["content_sha256"] != row["text_sha256"]:
                    issue("ARTIFACT_REVIEW_HASH_MISMATCH", "error", version_id,
                          "Artifact review hash differs from the registered temporal version.")
                if review["official_identifier"] != act_id:
                    issue("ARTIFACT_IDENTIFIER_MISMATCH", "error", version_id,
                          "Reviewed artifact identifier differs from the audited act_id.")
                if review["legal_content_verified"] or review["legal_validity_verified"]:
                    issue("UNEXPECTED_LEGAL_CERTIFICATION_FLAG", "error", version_id,
                          "Unexpected certification flag requires governance review.")

        local_order = sorted(local.values(), key=lambda x: (x["effective_from"], x["version_id"]))
        for previous, current in zip(local_order, local_order[1:]):
            previous_end = previous["effective_until"]
            current_start = current["effective_from"]
            if previous_end is None or previous_end > current_start:
                issue("LOCAL_INTERVAL_OVERLAP", "error", current["version_id"],
                      f"Local version {previous['version_id']} overlaps the next local version.")
            elif previous_end < current_start:
                issue("LOCAL_INTERVAL_GAP", "warning", current["version_id"],
                      f"Local timeline gap from {previous_end} to {current_start}.")

        error_count = sum(item["severity"] == "error" for item in issues)
        warning_count = sum(item["severity"] == "warning" for item in issues)
        return {
            "jurisdiction_id": "CZ",
            "act_id": act_id,
            "scope_id": scope_id,
            "source_snapshot_id": snapshot_id,
            "source_snapshot_verified": source_snapshot_verified,
            "expected_version_count": len(expected),
            "local_version_count": len(local),
            "matched_version_count": len(set(expected) & set(local)),
            "missing_version_ids": missing,
            "extra_local_version_ids": extra,
            "error_count": error_count,
            "warning_count": warning_count,
            "issues": issues,
            "timeline_metadata_complete_against_snapshot": error_count == 0 and warning_count == 0,
            "legal_content_verified": False,
            "legal_validity_verified": False,
            "legal_database_complete": False,
            "registration_performed": False,
        }
