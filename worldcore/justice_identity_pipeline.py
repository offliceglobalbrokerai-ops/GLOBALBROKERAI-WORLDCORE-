"""Fail-closed orchestration for daily source, detail identity and quarantine.

This is an evaluation pipeline, not a downloader or canonical importer. The
caller supplies already captured source/detail evidence and parser-produced
text. Successful identity checks only produce a review-ready assessment.
"""
from __future__ import annotations

import hashlib
from collections.abc import Mapping
from typing import Any

from worldcore.justice_identity_candidate_extractor import (
    JusticeIdentityCandidateExtractionError,
    build_identity_verification_metadata,
    extract_identity_candidates,
)
from worldcore.justice_identity_verification import (
    JusticeIdentityVerificationError,
    verify_detail_identity,
)
from worldcore.justice_ingest_batch import canonical_json_sha256
from worldcore.justice_quarantine import (
    build_quarantine_record,
    classify_duplicate,
)


class JusticeIdentityPipelineError(ValueError):
    """Raised when supplied pipeline evidence is structurally invalid."""


def evaluate_daily_decision_detail(
    daily_source_record: Mapping[str, Any],
    detail_response: Any,
    *,
    parser_text: str,
    parser_id: str,
    parser_version: str,
    observed_at_utc: str,
    existing_quarantine_records: list[Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """Evaluate one source/detail pair without network, persistence or promotion.

    All timestamps and parser output are caller-supplied. The exact detail
    response bytes are hashed and bound to the candidate extractor/verifier.
    Any parser or identity failure yields a structured quarantine record.
    """
    if not isinstance(daily_source_record, Mapping):
        raise JusticeIdentityPipelineError("daily_source_record must be an object")
    if not isinstance(parser_text, str) or not parser_text.strip():
        raise JusticeIdentityPipelineError("parser_text is required")
    if not isinstance(observed_at_utc, str) or not observed_at_utc.strip():
        raise JusticeIdentityPipelineError("observed_at_utc is required")
    for value, label in ((parser_id, "parser_id"), (parser_version, "parser_version")):
        if not isinstance(value, str) or not value.strip() or len(value) > 100:
            raise JusticeIdentityPipelineError(f"{label} is required and limited to 100 chars")
    if existing_quarantine_records is not None and not isinstance(existing_quarantine_records, list):
        raise JusticeIdentityPipelineError("existing_quarantine_records must be a list")

    source_fingerprint = canonical_json_sha256(daily_source_record)
    body = getattr(detail_response, "raw_body", None)
    body_hash = getattr(detail_response, "raw_response_sha256", None)
    if not isinstance(body, bytes) or not body:
        raise JusticeIdentityPipelineError("detail response must contain non-empty raw bytes")
    actual_body_hash = hashlib.sha256(body).hexdigest()
    if body_hash != actual_body_hash:
        raise JusticeIdentityPipelineError("detail response body digest mismatch")

    candidate_result: dict[str, Any] | None = None
    verification: dict[str, Any] | None = None
    failure_reasons: list[str] = []
    parser_error: str | None = None
    try:
        candidate_result = extract_identity_candidates(
            raw_body=body,
            content_type=getattr(detail_response, "content_type", ""),
            extracted_text=parser_text,
            extractor_id=parser_id,
            extractor_version=parser_version,
        )
        metadata = build_identity_verification_metadata(candidate_result)
        verification = verify_detail_identity(
            daily_source_record,
            detail_response,
            extracted_detail_metadata=metadata,
        )
        if candidate_result.get("extraction_status") != "candidate_complete":
            failure_reasons.append("ambiguous_evidence")
        if not verification.get("canonical_mapping_gate_passed"):
            checks = verification.get("checks", {})
            if any(value in {"mismatch", "unsupported", "non_200"} for value in checks.values()):
                failure_reasons.append("identity_mismatch")
            if any(value in {"missing", "incomplete", "pending"} for value in checks.values()):
                failure_reasons.append("missing_evidence")
    except (
        JusticeIdentityCandidateExtractionError,
        JusticeIdentityVerificationError,
        TypeError,
        ValueError,
    ) as exc:
        parser_error = str(exc)
        failure_reasons.append("parser_failure")

    duplicate_result = classify_duplicate(
        {
            "source_body_sha256": actual_body_hash,
            "source_record_fingerprint_sha256": source_fingerprint,
        },
        list(existing_quarantine_records or []),
    )
    if duplicate_result["duplicate_body"]:
        failure_reasons.append("duplicate_body")
    if duplicate_result["duplicate_source_record"]:
        failure_reasons.append("duplicate_source_record")

    # Identity readiness is deliberately not a promotion permission.
    identity_ready = bool(
        verification
        and verification.get("canonical_mapping_gate_passed") is True
        and not failure_reasons
    )
    quarantine = None
    if not identity_ready:
        if not failure_reasons:
            failure_reasons = ["manual_review_required"]
        quarantine = build_quarantine_record(
            source_body_sha256=actual_body_hash,
            source_record_fingerprint_sha256=source_fingerprint,
            extractor_id=parser_id,
            extractor_version=parser_version,
            reasons=sorted(set(failure_reasons)),
            evidence_refs=[
                f"sha256:body:{actual_body_hash}",
                f"sha256:source-record:{source_fingerprint}",
            ],
            observed_at_utc=observed_at_utc,
            details={
                "parser_error": parser_error,
                "verification_status": (
                    verification.get("verification_status") if verification else "not_run"
                ),
                "candidate_status": (
                    candidate_result.get("extraction_status") if candidate_result else "not_created"
                ),
            },
        )

    return {
        "pipeline_schema": "justice_identity_pipeline_assessment_v1",
        "pipeline_status": "identity_ready_for_human_review" if identity_ready else "quarantined",
        "source_record_fingerprint_sha256": source_fingerprint,
        "detail_body_sha256": actual_body_hash,
        "candidate_result": candidate_result,
        "verification_result": verification,
        "duplicate_assessment": duplicate_result,
        "quarantine_record": quarantine,
        "canonical_mapping_gate_passed": bool(
            verification and verification.get("canonical_mapping_gate_passed")
        ),
        "canonical_record_promotion_allowed": False,
        "legal_reuse_approved": False,
        "network_request_performed": False,
        "persistence_performed": False,
    }
