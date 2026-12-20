"""Deterministic quarantine records and append-only audit events for court ingestion.

This module stores review state only. It never creates canonical decision records,
approves legal reuse, or treats a matching case number as document identity.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Mapping

from worldcore.justice_ingest_batch import canonical_json_sha256


class JusticeQuarantineError(ValueError):
    """Raised when quarantine evidence or an audit transition is invalid."""


_ALLOWED_STATUSES = {
    "quarantined", "retry_scheduled", "retry_completed", "released_for_review",
}
_ALLOWED_REASONS = {
    "missing_evidence", "ambiguous_evidence", "conflicting_evidence",
    "invalid_evidence", "identity_mismatch", "duplicate_body",
    "duplicate_source_record", "unsupported_media_type", "parser_failure",
    "manual_review_required", "other",
}
def _sha256_or_none(value: Any, field: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or len(value) != 64:
        raise JusticeQuarantineError(f"{field} must be a lowercase SHA-256 hex digest")
    try:
        bytes.fromhex(value)
    except ValueError as exc:
        raise JusticeQuarantineError(f"{field} must be a lowercase SHA-256 hex digest") from exc
    if value.lower() != value:
        raise JusticeQuarantineError(f"{field} must be lowercase")
    return value


def _verify_content_id(payload: Mapping[str, Any], id_field: str, error_label: str) -> None:
    supplied = payload.get(id_field)
    content = {key: value for key, value in payload.items() if key != id_field}
    if not isinstance(supplied, str) or supplied != canonical_json_sha256(content):
        raise JusticeQuarantineError(f"{error_label} does not match its content")


def build_quarantine_record(
    *,
    source_body_sha256: str | None,
    source_record_fingerprint_sha256: str | None,
    extractor_id: str,
    extractor_version: str,
    reasons: list[str],
    evidence_refs: list[str] | None = None,
    observed_at_utc: str,
    details: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a stable, content-addressed quarantine record.

    The timestamp is an explicit input and therefore part of the record identity.
    """
    body_hash = _sha256_or_none(source_body_sha256, "source_body_sha256")
    source_hash = _sha256_or_none(
        source_record_fingerprint_sha256, "source_record_fingerprint_sha256"
    )
    if not body_hash and not source_hash:
        raise JusticeQuarantineError("at least one source fingerprint is required")
    for value, name in ((extractor_id, "extractor_id"),
                        (extractor_version, "extractor_version"),
                        (observed_at_utc, "observed_at_utc")):
        if not isinstance(value, str) or not value.strip() or len(value) > 200:
            raise JusticeQuarantineError(f"{name} is required")
    if not isinstance(reasons, list) or not reasons:
        raise JusticeQuarantineError("at least one quarantine reason is required")
    if any(reason not in _ALLOWED_REASONS for reason in reasons):
        raise JusticeQuarantineError("unsupported quarantine reason")
    if len(set(reasons)) != len(reasons):
        raise JusticeQuarantineError("quarantine reasons must be unique")
    refs = evidence_refs or []
    if not isinstance(refs, list) or any(
        not isinstance(ref, str) or not ref.strip() or len(ref) > 500 for ref in refs
    ):
        raise JusticeQuarantineError("evidence_refs must contain non-empty strings")
    if details is not None and not isinstance(details, Mapping):
        raise JusticeQuarantineError("details must be an object")
    try:
        safe_details = json.loads(json.dumps(
            dict(details or {}), ensure_ascii=False, sort_keys=True, allow_nan=False
        ))
    except (TypeError, ValueError) as exc:
        raise JusticeQuarantineError("details must be JSON serializable") from exc

    payload = {
        "quarantine_schema": "justice_quarantine_record_v1",
        "status": "quarantined",
        "source_body_sha256": body_hash,
        "source_record_fingerprint_sha256": source_hash,
        "extractor_id": extractor_id,
        "extractor_version": extractor_version,
        "reasons": sorted(reasons),
        "evidence_refs": sorted(set(refs)),
        "observed_at_utc": observed_at_utc,
        "details": safe_details,
        "retry": {"attempts": 0, "max_attempts": 3, "state": "not_scheduled"},
        "canonical_record_promotion_allowed": False,
        "legal_reuse_approved": False,
    }
    payload["quarantine_record_id"] = canonical_json_sha256(payload)
    return payload


def classify_duplicate(
    candidate: Mapping[str, Any], existing: list[Mapping[str, Any]]
) -> dict[str, Any]:
    """Compare exact document bytes and source-row identity as separate signals."""
    body_hash = _sha256_or_none(candidate.get("source_body_sha256"), "source_body_sha256")
    source_hash = _sha256_or_none(
        candidate.get("source_record_fingerprint_sha256"),
        "source_record_fingerprint_sha256",
    )
    body_matches: list[str] = []
    source_matches: list[str] = []
    for item in existing:
        record_id = item.get("quarantine_record_id")
        if not isinstance(record_id, str):
            continue
        if body_hash and item.get("source_body_sha256") == body_hash:
            body_matches.append(record_id)
        if source_hash and item.get("source_record_fingerprint_sha256") == source_hash:
            source_matches.append(record_id)
    return {
        "duplicate_body": bool(body_matches),
        "duplicate_body_record_ids": sorted(set(body_matches)),
        "duplicate_source_record": bool(source_matches),
        "duplicate_source_record_ids": sorted(set(source_matches)),
        "same_case_number_is_not_a_duplicate_rule": True,
    }


def transition_quarantine_record(
    record: Mapping[str, Any],
    *,
    event_type: str,
    occurred_at_utc: str,
    retry_limit: int = 3,
    retry_delay_seconds: int | None = None,
) -> dict[str, Any]:
    """Return one deterministic audit event; no transition can promote a record."""
    if not isinstance(record, Mapping) or record.get(
        "quarantine_schema"
    ) != "justice_quarantine_record_v1":
        raise JusticeQuarantineError("invalid quarantine record")
    _verify_content_id(record, "quarantine_record_id", "quarantine record ID")
    if record.get("canonical_record_promotion_allowed") is not False:
        raise JusticeQuarantineError("quarantine record must remain non-promotable")
    if record.get("legal_reuse_approved") is not False:
        raise JusticeQuarantineError("quarantine record cannot approve legal reuse")
    if event_type not in _ALLOWED_STATUSES:
        raise JusticeQuarantineError("unsupported quarantine event")
    if not isinstance(occurred_at_utc, str) or not occurred_at_utc.strip():
        raise JusticeQuarantineError("occurred_at_utc is required")
    if type(retry_limit) is not int or not 0 <= retry_limit <= 10:
        raise JusticeQuarantineError("retry_limit must be between 0 and 10")
    retry = dict(record.get("retry") or {})
    attempts = retry.get("attempts")
    if type(attempts) is not int or attempts < 0:
        raise JusticeQuarantineError("retry attempts are invalid")
    if event_type == "retry_scheduled":
        if type(retry_delay_seconds) is not int or not 1 <= retry_delay_seconds <= 86400:
            raise JusticeQuarantineError("retry delay must be between 1 and 86400 seconds")
        if attempts >= retry_limit:
            raise JusticeQuarantineError("retry limit reached")
        retry.update({
            "attempts": attempts + 1,
            "max_attempts": retry_limit,
            "state": "scheduled",
            "delay_seconds": retry_delay_seconds,
        })
    elif event_type == "retry_completed":
        if retry.get("state") != "scheduled":
            raise JusticeQuarantineError("retry completion requires a scheduled retry")
        retry["state"] = "completed"
    elif event_type == "released_for_review":
        if record.get("status") not in {"quarantined", "retry_completed"}:
            raise JusticeQuarantineError("record is not eligible for review release")
    elif event_type == "quarantined" and record.get("status") != "quarantined":
        raise JusticeQuarantineError("only a quarantined record can emit this event")

    event = {
        "event_schema": "justice_quarantine_event_v1",
        "event_type": event_type,
        "quarantine_record_id": record.get("quarantine_record_id"),
        "occurred_at_utc": occurred_at_utc,
        "retry": retry,
        "canonical_record_promotion_allowed": False,
        "legal_reuse_approved": False,
    }
    event["event_id"] = canonical_json_sha256(event)
    return event


def append_quarantine_event(ledger_path: str | Path, event: Mapping[str, Any]) -> bool:
    """Append one JSONL event; identical event IDs are idempotent, conflicts fail.

    Returns False for an already-present byte-equivalent event and True when
    a new event line is appended. The ledger is never rewritten by this API.
    """
    if not isinstance(event, Mapping) or event.get(
        "event_schema"
    ) != "justice_quarantine_event_v1":
        raise JusticeQuarantineError("invalid audit event")
    _verify_content_id(event, "event_id", "audit event ID")
    if event.get("legal_reuse_approved") is not False:
        raise JusticeQuarantineError("audit event cannot approve legal reuse")
    if event.get("canonical_record_promotion_allowed") is not False:
        raise JusticeQuarantineError("audit event cannot promote a record")
    encoded = json.dumps(
        dict(event), ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8") + b"\n"
    path = Path(ledger_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    existing_by_id: dict[str, bytes] = {}
    if path.exists():
        with path.open("rb") as stream:
            for line_number, line in enumerate(stream, 1):
                try:
                    parsed = json.loads(line)
                    event_id = parsed["event_id"]
                except (json.JSONDecodeError, KeyError, TypeError) as exc:
                    raise JusticeQuarantineError(
                        f"malformed audit ledger line {line_number}"
                    ) from exc
                if event_id in existing_by_id and existing_by_id[event_id] != line:
                    raise JusticeQuarantineError("conflicting duplicate event ID in ledger")
                existing_by_id[event_id] = line
    event_id = event.get("event_id")
    if not isinstance(event_id, str):
        raise JusticeQuarantineError("event_id is required")
    prior = existing_by_id.get(event_id)
    if prior is not None:
        if prior != encoded:
            raise JusticeQuarantineError("event ID already exists with different content")
        return False
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    try:
        written = os.write(descriptor, encoded)
        if written != len(encoded):
            raise JusticeQuarantineError("audit event append was incomplete")
        os.fsync(descriptor)
    finally:
        os.close(descriptor)
    return True
