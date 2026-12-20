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


def evaluate_pdf_daily_decision_detail(
    daily_source_record: Mapping[str, Any],
    detail_response: Any,
    *,
    observed_at_utc: str,
    existing_quarantine_records: list[Mapping[str, Any]] | None = None,
    max_bytes: int = 32 * 1024 * 1024,
    max_pages: int = 500,
    max_page_chars: int = 250_000,
    max_total_chars: int = 2_000_000,
) -> dict[str, Any]:
    """Parse one captured PDF response and bind its output into identity review.

    The caller must archive the exact response bytes before calling this
    function. Parser output is accepted only when its schema, status, media
    type, byte count and raw-body SHA-256 match the supplied response. Parser
    failures become quarantine assessments; they never authorize promotion.
    """
    from worldcore.justice_pdf_isolated import (
        JusticePDFIsolationError,
        parse_justice_pdf_isolated,
    )
    from worldcore.justice_pdf_parser import JusticePDFParserError

    body = getattr(detail_response, "raw_body", None)
    if not isinstance(body, bytes) or not body:
        raise JusticeIdentityPipelineError("detail response must contain non-empty raw bytes")
    actual_hash = hashlib.sha256(body).hexdigest()
    if getattr(detail_response, "raw_response_sha256", None) != actual_hash:
        raise JusticeIdentityPipelineError("detail response body digest mismatch")

    parser_result: dict[str, Any] | None = None
    parser_failure: str | None = None
    try:
        parser_result = parse_justice_pdf_isolated(
            body,
            getattr(detail_response, "content_type", ""),
            policy={
                "max_bytes": max_bytes,
                "max_pages": max_pages,
                "max_page_chars": max_page_chars,
                "max_total_chars": max_total_chars,
            },
        )
        expected = {
            "parser_schema": "justice_pdf_text_extraction_v1",
            "status": "pdf_text_extracted_candidate",
            "content_type": "application/pdf",
            "raw_body_bytes": len(body),
            "raw_body_sha256": actual_hash,
            "ocr_performed": False,
            "raw_source_modified": False,
            "canonical_record_promotion_allowed": False,
            "legal_reuse_approved": False,
        }
        for field, value in expected.items():
            if parser_result.get(field) != value:
                raise JusticePDFParserError(f"PDF parser result failed binding check: {field}")
        parser_text_value = parser_result.get("extracted_text")
        parser_id_value = parser_result.get("parser_id")
        parser_version_value = parser_result.get("parser_version")
        if (
            not isinstance(parser_text_value, str) or not parser_text_value.strip()
            or not isinstance(parser_id_value, str) or not parser_id_value.strip()
            or not isinstance(parser_version_value, str) or not parser_version_value.strip()
        ):
            raise JusticePDFParserError("PDF parser result is missing text or parser identity")
        text_hash = hashlib.sha256(parser_text_value.encode("utf-8")).hexdigest()
        if parser_result.get("extracted_text_sha256") != text_hash:
            raise JusticePDFParserError("PDF parser extracted-text digest mismatch")
    except (JusticePDFParserError, JusticePDFIsolationError) as exc:
        parser_failure = str(exc)[:500]
        parser_text_value = "PDF_PARSER_FAILURE: " + parser_failure
        parser_id_value = "pypdf"
        parser_version_value = "unavailable"

    assessment = evaluate_daily_decision_detail(
        daily_source_record,
        detail_response,
        parser_text=parser_text_value,
        parser_id=parser_id_value,
        parser_version=parser_version_value,
        observed_at_utc=observed_at_utc,
        existing_quarantine_records=existing_quarantine_records,
    )
    if parser_failure is not None:
        assessment["pipeline_status"] = "quarantined"
        assessment["canonical_mapping_gate_passed"] = False
        assessment["canonical_record_promotion_allowed"] = False
        assessment["legal_reuse_approved"] = False
        assessment["format_parser"] = {
            "parser_schema": "justice_pdf_text_extraction_v1",
            "status": "parser_failed",
            "parser_id": "pypdf",
            "parser_version": "unavailable",
            "raw_body_sha256": actual_hash,
            "error": parser_failure,
        }
        if assessment.get("quarantine_record") is not None:
            prior = assessment["quarantine_record"]
            reasons = sorted(set(prior.get("reasons", [])) | {"pdf_parser_failure"})
            assessment["quarantine_record"] = build_quarantine_record(
                source_body_sha256=actual_hash,
                source_record_fingerprint_sha256=assessment["source_record_fingerprint_sha256"],
                extractor_id="pypdf",
                extractor_version="unavailable",
                reasons=reasons,
                evidence_refs=[
                    f"sha256:body:{actual_hash}",
                    f"sha256:source-record:{assessment['source_record_fingerprint_sha256']}",
                ],
                observed_at_utc=observed_at_utc,
                details={
                    "parser_error": parser_failure,
                    "parser_status": "parser_failed",
                    "verification_status": (
                        assessment.get("verification_result", {}).get("verification_status")
                        if assessment.get("verification_result") else "not_run"
                    ),
                },
            )
    else:
        assessment["format_parser"] = {
            "parser_schema": parser_result["parser_schema"],
            "status": parser_result["status"],
            "parser_id": parser_result["parser_id"],
            "parser_version": parser_result["parser_version"],
            "raw_body_sha256": parser_result["raw_body_sha256"],
            "extracted_text_sha256": parser_result["extracted_text_sha256"],
            "page_count": parser_result["page_count"],
            "ocr_performed": False,
            "active_content_status": parser_result["active_content_status"],
            "process_isolation_enforced": parser_result["process_isolation_enforced"],
        }
    assessment["canonical_record_promotion_allowed"] = False
    assessment["legal_reuse_approved"] = False
    assessment["network_request_performed"] = False
    assessment["persistence_performed"] = False
    return assessment


def archive_and_evaluate_pdf_daily_decision_detail(
    daily_source_record: Mapping[str, Any],
    detail_response: Any,
    *,
    archive_root: Any,
    batch_id: str,
    item_id: str,
    observed_at_utc: str,
    existing_quarantine_records: list[Mapping[str, Any]] | None = None,
    max_bytes: int = 32 * 1024 * 1024,
    max_pages: int = 500,
    max_page_chars: int = 250_000,
    max_total_chars: int = 2_000_000,
) -> dict[str, Any]:
    """Persist, read back and verify raw PDF evidence before parsing it."""
    import json
    from pathlib import Path
    from worldcore.justice_raw_archive import persist_raw_detail_response

    if not isinstance(daily_source_record, Mapping):
        raise JusticeIdentityPipelineError("daily_source_record must be an object")
    body = getattr(detail_response, "raw_body", None)
    if not isinstance(body, bytes) or not body:
        raise JusticeIdentityPipelineError("detail response must contain non-empty raw bytes")
    actual_hash = hashlib.sha256(body).hexdigest()
    if getattr(detail_response, "raw_response_sha256", None) != actual_hash:
        raise JusticeIdentityPipelineError("detail response body digest mismatch")

    receipt = persist_raw_detail_response(
        detail_response, archive_root=Path(archive_root), batch_id=batch_id,
        item_id=item_id, source_daily_record=dict(daily_source_record),
    )
    if receipt.get("persisted") is not True:
        raise JusticeIdentityPipelineError("raw archive did not confirm persistence")
    if receipt.get("raw_response_sha256") != actual_hash:
        raise JusticeIdentityPipelineError("archive receipt digest mismatch")
    if receipt.get("raw_response_bytes") != len(body):
        raise JusticeIdentityPipelineError("archive receipt byte count mismatch")

    body_path = Path(receipt["raw_response_file"])
    manifest_path = Path(receipt["manifest_file"])
    try:
        archived_body = body_path.read_bytes()
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, KeyError, TypeError) as exc:
        raise JusticeIdentityPipelineError("raw archive read-back failed") from exc
    if not isinstance(manifest, dict):
        raise JusticeIdentityPipelineError("raw archive manifest must be an object")

    source_fingerprint = canonical_json_sha256(daily_source_record)
    expected = {
        "batch_id": batch_id, "item_id": item_id,
        "record_kind": "decision_detail",
        "requested_uri": getattr(detail_response, "requested_uri", None),
        "final_uri": getattr(detail_response, "final_uri", None),
        "http_status": getattr(detail_response, "status_code", None),
        "content_type": getattr(detail_response, "content_type", None),
        "raw_response_bytes": len(body), "raw_response_sha256": actual_hash,
        "raw_response_file": body_path.name,
        "source_daily_record_fingerprint_sha256": source_fingerprint,
        "source_daily_record_binding_status": "uri_and_uuid_matched",
        "source_daily_detail_uuid": item_id,
        "detail_route_contract_verified": False,
        "detail_response_importable": False, "decision_record_promoted": False,
        "source_verified": False, "legal_reuse_approved": False,
    }
    for field, value in expected.items():
        if manifest.get(field) != value:
            raise JusticeIdentityPipelineError(f"raw archive manifest binding mismatch: {field}")
    if archived_body != body:
        raise JusticeIdentityPipelineError("archived raw bytes differ from captured response")
    if hashlib.sha256(archived_body).hexdigest() != actual_hash:
        raise JusticeIdentityPipelineError("archived raw body digest mismatch")

    result = evaluate_pdf_daily_decision_detail(
        daily_source_record, detail_response, observed_at_utc=observed_at_utc,
        existing_quarantine_records=existing_quarantine_records,
        max_bytes=max_bytes, max_pages=max_pages,
        max_page_chars=max_page_chars, max_total_chars=max_total_chars,
    )
    result["archive_verification"] = {
        "status": "persisted_and_read_back_verified",
        "raw_body_sha256": actual_hash, "raw_body_bytes": len(archived_body),
        "source_record_fingerprint_sha256": source_fingerprint,
        "body_file": str(body_path), "manifest_file": str(manifest_path),
        "resumed_existing": bool(receipt.get("resumed_existing")),
    }
    result["persistence_performed"] = True
    result["canonical_record_promotion_allowed"] = False
    result["legal_reuse_approved"] = False
    return result
