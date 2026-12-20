"""Evidence-based identity gate for candidate court decision details.

This module never parses document bytes. A future format-specific parser must
supply independently extracted detail metadata before a record can be promoted.
"""
from __future__ import annotations

import hashlib
from collections.abc import Mapping
from typing import Any
from urllib.parse import urlsplit
from uuid import UUID

from worldcore.justice_daily_record import JusticeDailyRecordError, map_daily_record
from worldcore.justice_ingest_batch import canonical_json_sha256
from worldcore.justice_detail_probe import JusticeRawDetailResponse


class JusticeIdentityVerificationError(ValueError):
    """Raised when identity evidence is malformed."""


_REQUIRED_DETAIL_FIELDS = (
    "court_name_original",
    "source_identifier_raw",
    "decision_date",
    "decision_type",
    "source_identifier_classification",
    "extraction_status",
    "extractor_id",
    "extractor_version",
    "extraction_source_body_sha256",
)
_MISSING_CHECK_BY_FIELD = {
    "court_name_original": "court_identity",
    "source_identifier_raw": "source_identifier_identity",
    "decision_date": "decision_date_identity",
    "decision_type": "decision_type",
    "source_identifier_classification": "source_identifier_classification",
    "extraction_status": "detail_extraction_status",
    "extractor_id": "detail_extractor_identity",
    "extractor_version": "detail_extractor_identity",
    "extraction_source_body_sha256": "extraction_body_binding",
}


def _detail_uuid(uri: str) -> str:
    try:
        parsed = urlsplit(uri)
        if parsed.scheme != "https" or parsed.hostname != "rozhodnuti.justice.cz":
            raise ValueError
        if parsed.port not in (None, 443) or parsed.username or parsed.password:
            raise ValueError
        if parsed.query or parsed.fragment:
            raise ValueError
        prefix = "/api/finaldoc/"
        if not parsed.path.startswith(prefix):
            raise ValueError
        raw_id = parsed.path[len(prefix):]
        if "/" in raw_id:
            raise ValueError
        return str(UUID(raw_id))
    except (ValueError, AttributeError) as exc:
        raise JusticeIdentityVerificationError("invalid finaldoc identity URI") from exc


def verify_detail_identity(
    daily_source_record: Mapping[str, Any],
    detail_response: JusticeRawDetailResponse,
    *,
    extracted_detail_metadata: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Compare daily source identity with independently extracted detail fields.

    Missing detail metadata is a normal blocked state, not an error. The raw
    response digest and URI are checked, but bytes are not interpreted here.
    """
    if not isinstance(daily_source_record, Mapping):
        raise JusticeIdentityVerificationError("daily source record must be an object")
    if not isinstance(detail_response, JusticeRawDetailResponse):
        raise JusticeIdentityVerificationError("detail_response has an invalid type")

    try:
        daily = map_daily_record(daily_source_record)
    except (JusticeDailyRecordError, TypeError, ValueError) as exc:
        raise JusticeIdentityVerificationError("daily source record is invalid") from exc

    raw_hash = canonical_json_sha256(daily_source_record)
    source_uri = daily.get("detail_endpoint_candidate")
    if not isinstance(source_uri, str):
        result_uri_status = "blocked_no_finaldoc_candidate"
        source_uuid = None
    else:
        source_uuid = _detail_uuid(source_uri)
        result_uri_status = "matched" if (
            detail_response.requested_uri == source_uri
            and detail_response.final_uri == source_uri
        ) else "mismatch"

    response_hash_valid = (
        isinstance(detail_response.raw_body, bytes)
        and hashlib.sha256(detail_response.raw_body).hexdigest()
        == detail_response.raw_response_sha256
    )
    response_status = "http_200" if detail_response.status_code == 200 else "non_200"
    content_type = detail_response.content_type
    normalized_content_type = (
        content_type.split(";", 1)[0].strip().lower()
        if isinstance(content_type, str) else ""
    )
    content_type_status = (
        "present_non_html" if normalized_content_type
        and normalized_content_type != "text/html" else "missing_or_html"
    )
    checks: dict[str, str] = {
        "daily_record_hash": "computed",
        "detail_uri_uuid": "matched" if source_uuid else "missing",
        "detail_uri_binding": result_uri_status,
        "detail_http_status": response_status,
        "detail_content_type": content_type_status,
        "detail_body_sha256": "matched" if response_hash_valid else "mismatch",
        "court_identity": "pending",
        "source_identifier_identity": "pending",
        "decision_date_identity": "pending",
        "decision_type": "pending",
        "source_identifier_classification": "pending",
        "detail_extraction_status": "pending",
        "detail_extractor_identity": "pending",
        "extraction_body_binding": "pending",
    }

    metadata = extracted_detail_metadata
    if metadata is not None and not isinstance(metadata, Mapping):
        raise JusticeIdentityVerificationError("extracted detail metadata must be an object")
    if metadata is not None:
        for field in _REQUIRED_DETAIL_FIELDS:
            value = metadata.get(field)
            if not isinstance(value, str) or not value.strip():
                checks[_MISSING_CHECK_BY_FIELD[field]] = "missing"
            elif field == "court_name_original":
                checks["court_identity"] = (
                    "matched" if value.strip() == daily["court_name_original"] else "mismatch"
                )
            elif field == "source_identifier_raw":
                checks["source_identifier_identity"] = (
                    "matched" if value.strip() == daily["source_identifier_raw"] else "mismatch"
                )
            elif field == "decision_date":
                checks["decision_date_identity"] = (
                    "matched" if value.strip() == daily["decision_date"] else "mismatch"
                )
            elif field == "decision_type":
                checks["decision_type"] = (
                    "matched" if value in {"judgment", "resolution", "order", "other"}
                    else "unsupported"
                )
            elif field == "source_identifier_classification":
                checks["source_identifier_classification"] = (
                    "matched" if value in {"spisova_znacka", "cislo_jednaci"}
                    else "unsupported"
                )
            elif field == "extraction_status":
                checks["detail_extraction_status"] = (
                    "matched" if value == "complete" else "incomplete"
                )
            elif field in {"extractor_id", "extractor_version"}:
                checks["detail_extractor_identity"] = (
                    "matched" if all(
                        isinstance(metadata.get(name), str) and metadata.get(name).strip()
                        for name in ("extractor_id", "extractor_version")
                    ) else "missing"
                )
            elif field == "extraction_source_body_sha256":
                checks["extraction_body_binding"] = (
                    "matched" if value == detail_response.raw_response_sha256 else "mismatch"
                )

    required = (
        "detail_uri_uuid", "detail_uri_binding", "detail_http_status",
        "detail_content_type", "detail_body_sha256", "court_identity",
        "source_identifier_identity", "decision_date_identity", "decision_type",
        "source_identifier_classification", "detail_extraction_status",
        "detail_extractor_identity", "extraction_body_binding",
    )
    promoted = all(checks.get(key) in {"matched", "http_200", "present_non_html"} for key in required)
    return {
        "verification_schema": "justice_decision_identity_v1",
        "verification_status": "verified_identity_ready_for_canonical_mapping"
        if promoted else "blocked_pending_identity_evidence",
        "source_record_fingerprint_sha256": raw_hash,
        "source_identifier_raw": daily["source_identifier_raw"],
        "source_identifier_classification": "unverified",
        "source_court_name_original": daily["court_name_original"],
        "source_detail_uuid": source_uuid,
        "detail_body_sha256": detail_response.raw_response_sha256,
        "checks": checks,
        "canonical_mapping_gate_passed": promoted,
        "canonical_record_promotion_allowed": False,
        "raw_document_interpreted": False,
        "legal_reuse_approved": False,
    }
