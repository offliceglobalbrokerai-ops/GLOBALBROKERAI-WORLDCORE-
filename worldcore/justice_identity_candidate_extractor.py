"""Conservative identity candidate extraction from parser-produced document text.

This module does not parse PDF/HTML/JSON bytes. A format-specific parser must
supply text and bind it to the exact archived body hash. Only explicitly
labelled fields are candidates; ambiguous or absent values remain quarantined.
"""
from __future__ import annotations

import hashlib
import re
from typing import Any


class JusticeIdentityCandidateExtractionError(ValueError):
    """Raised when parser output or its provenance is invalid."""


_LABEL_PATTERNS = {
    "court_name_original": re.compile(
        r"(?im)^\s*(?:soud|název\s+soudu)\s*[:\-]\s*(?P<value>[^\r\n]{3,180})\s*$"
    ),
    "decision_date": re.compile(
        r"(?im)^\s*(?:datum\s+vydání|vydáno\s+dne)\s*[:\-]\s*"
        r"(?P<value>(?:\d{1,2}\.\s*\d{1,2}\.\s*\d{4}|\d{4}-\d{2}-\d{2}))\s*$"
    ),
    "case_file_number": re.compile(
        r"(?im)^\s*spisová\s+značka\s*[:\-]\s*(?P<value>[^\r\n]{2,100})\s*$"
    ),
    "docket_number": re.compile(
        r"(?im)^\s*číslo\s+jednací\s*[:\-]\s*(?P<value>[^\r\n]{2,100})\s*$"
    ),
}
_DECISION_TYPE_PATTERNS = (
    ("judgment", re.compile(r"(?im)^\s*(?:rozsudek|rozsudkem)\s*$")),
    ("resolution", re.compile(r"(?im)^\s*(?:usnesení|usnesením)\s*$")),
    ("order", re.compile(r"(?im)^\s*(?:příkaz|příkazem)\s*$")),
)


def _matches(pattern: re.Pattern[str], text: str) -> list[dict[str, Any]]:
    return [
        {
            "value": match.group("value").strip(),
            "start": match.start("value"),
            "end": match.end("value"),
            "label_start": match.start(),
            "label_end": match.end(),
        }
        for match in pattern.finditer(text)
    ]


def _normalize_date(value: str) -> str | None:
    match = re.fullmatch(r"(\d{1,2})\.\s*(\d{1,2})\.\s*(\d{4})", value)
    if match:
        day, month, year = (int(part) for part in match.groups())
        try:
            from datetime import date
            return date(year, month, day).isoformat()
        except ValueError:
            return None
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        from datetime import date
        try:
            return date.fromisoformat(value).isoformat()
        except ValueError:
            return None
    return None


def extract_identity_candidates(
    *,
    raw_body: bytes,
    content_type: str,
    extracted_text: str,
    extractor_id: str,
    extractor_version: str,
) -> dict[str, Any]:
    """Return evidence-backed candidates, never a canonical decision record."""
    if not isinstance(raw_body, bytes) or not raw_body:
        raise JusticeIdentityCandidateExtractionError("raw_body must be non-empty bytes")
    if not isinstance(content_type, str) or not content_type.strip():
        raise JusticeIdentityCandidateExtractionError("content_type is required")
    media_type = content_type.split(";", 1)[0].strip().lower()
    if media_type not in {
        "application/pdf", "application/json", "text/html", "text/plain",
        "application/octet-stream",
    }:
        raise JusticeIdentityCandidateExtractionError("unsupported detail media type")
    if not isinstance(extracted_text, str) or not extracted_text.strip():
        raise JusticeIdentityCandidateExtractionError("parser-produced text is required")
    if len(extracted_text) > 2_000_000:
        raise JusticeIdentityCandidateExtractionError("extracted text exceeds size limit")
    for value, label in ((extractor_id, "extractor_id"), (extractor_version, "extractor_version")):
        if not isinstance(value, str) or not value.strip() or len(value) > 100:
            raise JusticeIdentityCandidateExtractionError(f"{label} is invalid")

    body_hash = hashlib.sha256(raw_body).hexdigest()
    evidence: dict[str, list[dict[str, Any]]] = {
        field: _matches(pattern, extracted_text)
        for field, pattern in _LABEL_PATTERNS.items()
    }
    candidates: dict[str, Any] = {}
    statuses: dict[str, str] = {}
    for field, matches in evidence.items():
        if len(matches) == 1:
            candidate = matches[0]["value"]
            if field == "decision_date":
                normalized = _normalize_date(candidate)
                if normalized is None:
                    statuses[field] = "invalid"
                    continue
                candidate = normalized
            candidates[field] = candidate
            statuses[field] = "candidate"
        elif not matches:
            statuses[field] = "missing"
        else:
            statuses[field] = "ambiguous_multiple_matches"

    type_matches = [
        {"decision_type": kind, "start": match.start(), "end": match.end()}
        for kind, pattern in _DECISION_TYPE_PATTERNS
        for match in pattern.finditer(extracted_text)
    ]
    if len(type_matches) == 1:
        candidates["decision_type"] = type_matches[0]["decision_type"]
        statuses["decision_type"] = "candidate"
    elif not type_matches:
        statuses["decision_type"] = "missing"
    else:
        statuses["decision_type"] = "ambiguous_multiple_matches"

    identifier_fields = [name for name in ("case_file_number", "docket_number")
                         if statuses.get(name) == "candidate"]
    if len(identifier_fields) == 1:
        candidates["source_identifier_classification"] = (
            "spisova_znacka" if identifier_fields[0] == "case_file_number"
            else "cislo_jednaci"
        )
        statuses["source_identifier_classification"] = "candidate_from_explicit_label"
    elif len(identifier_fields) > 1:
        statuses["source_identifier_classification"] = "ambiguous_both_labels_present"
    else:
        statuses["source_identifier_classification"] = "missing"

    blocking = {
        "court_name_original", "decision_date", "decision_type",
        "source_identifier_classification",
    }
    quarantine_reasons = [
        f"{field}:{statuses.get(field, 'missing')}"
        for field in sorted(blocking)
        if statuses.get(field) not in {"candidate", "candidate_from_explicit_label"}
    ]
    if statuses["source_identifier_classification"] == "ambiguous_both_labels_present":
        quarantine_reasons.append("identifier_labels_conflict")
    return {
        "candidate_schema": "justice_identity_candidates_v1",
        "extraction_status": "candidate_complete" if not quarantine_reasons else "quarantined",
        "candidates": candidates,
        "field_status": statuses,
        "evidence": evidence,
        "decision_type_evidence": type_matches,
        "raw_body_sha256": body_hash,
        "content_type": media_type,
        "extractor_id": extractor_id,
        "extractor_version": extractor_version,
        "extracted_text_sha256": hashlib.sha256(extracted_text.encode("utf-8")).hexdigest(),
        "quarantine_reasons": quarantine_reasons,
        "source_identifier_classification": "unverified",
        "canonical_record_promotion_allowed": False,
        "legal_reuse_approved": False,
    }


def build_identity_verification_metadata(candidate_result: dict[str, Any]) -> dict[str, str]:
    """Adapt extractor output to the identity verifier's explicit input contract.

    This is a field-name adapter only. It does not validate the source, approve
    reuse, or promote a record. Incomplete candidates are passed as incomplete
    so the verifier remains fail-closed.
    """
    if not isinstance(candidate_result, dict):
        raise JusticeIdentityCandidateExtractionError("candidate_result must be an object")
    if candidate_result.get("candidate_schema") != "justice_identity_candidates_v1":
        raise JusticeIdentityCandidateExtractionError("unsupported candidate schema")
    candidates = candidate_result.get("candidates")
    if not isinstance(candidates, dict):
        raise JusticeIdentityCandidateExtractionError("candidate fields must be an object")

    identifier_kind = candidates.get("source_identifier_classification")
    identifier_field = {
        "spisova_znacka": "case_file_number",
        "cislo_jednaci": "docket_number",
    }.get(identifier_kind)
    source_identifier = candidates.get(identifier_field) if identifier_field else None
    required_values = {
        "court_name_original": candidates.get("court_name_original"),
        "source_identifier_raw": source_identifier,
        "decision_date": candidates.get("decision_date"),
        "decision_type": candidates.get("decision_type"),
        "source_identifier_classification": identifier_kind,
        "extractor_id": candidate_result.get("extractor_id"),
        "extractor_version": candidate_result.get("extractor_version"),
        "extraction_source_body_sha256": candidate_result.get("raw_body_sha256"),
    }
    adapted = {
        key: value for key, value in required_values.items()
        if isinstance(value, str) and value.strip()
    }
    adapted["extraction_status"] = (
        "complete" if candidate_result.get("extraction_status") == "candidate_complete"
        and len(adapted) == len(required_values) else "quarantined"
    )
    return adapted
