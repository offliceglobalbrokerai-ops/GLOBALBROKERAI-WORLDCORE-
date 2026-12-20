"""Deterministic archive receipts for retrieved justice.cz API pages.

This module creates metadata only. It never writes files, uploads payloads,
or claims that a source record is legally reusable.
"""
from __future__ import annotations

import hashlib
from collections.abc import Mapping
from typing import Any

from worldcore.justice_http_transport import JusticeHttpResponse


class JusticeArchiveReceiptError(ValueError):
    """Raised when a response cannot produce a complete archive receipt."""


def build_page_archive_receipt(
    response: JusticeHttpResponse,
    *,
    batch_id: str,
    page_number: int,
    record_count: int,
    source_schema_version: str = "unverified",
    license_status: str = "requires_review",
    anonymization_status: str = "source_claim_not_independently_verified",
) -> dict[str, Any]:
    """Build a reproducible receipt for exact response bytes, without persisting them."""
    if not isinstance(response, JusticeHttpResponse):
        raise JusticeArchiveReceiptError("response must be a JusticeHttpResponse")
    if not isinstance(batch_id, str) or not batch_id.strip():
        raise JusticeArchiveReceiptError("batch_id must be non-empty text")
    if type(page_number) is not int or page_number < 0:
        raise JusticeArchiveReceiptError("page_number must be a non-negative integer")
    if type(record_count) is not int or record_count < 0:
        raise JusticeArchiveReceiptError("record_count must be a non-negative integer")
    if not isinstance(response.raw_body, bytes):
        raise JusticeArchiveReceiptError("raw response body must be bytes")
    if response.status_code != 200:
        raise JusticeArchiveReceiptError("only HTTP 200 responses can be archived")
    if "json" not in response.content_type.lower():
        raise JusticeArchiveReceiptError("response content type is not JSON")
    if not all(isinstance(value, str) and value for value in (
        source_schema_version, license_status, anonymization_status
    )):
        raise JusticeArchiveReceiptError("status fields must be non-empty strings")

    return {
        "receipt_version": "1.0",
        "batch_id": batch_id,
        "source_system": "justice.cz",
        "requested_uri": response.requested_uri,
        "final_uri": response.final_uri,
        "http_status": response.status_code,
        "content_type": response.content_type,
        "etag": response.etag,
        "last_modified": response.last_modified,
        "retrieved_at_utc": response.retrieved_at_utc,
        "page_number": page_number,
        "record_count": record_count,
        "raw_response_bytes": len(response.raw_body),
        "raw_response_sha256": hashlib.sha256(response.raw_body).hexdigest(),
        "source_schema_version": source_schema_version,
        "license_status": license_status,
        "anonymization_status": anonymization_status,
        "source_verified": False,
        "legal_reuse_approved": False,
        "payload_persisted": False,
    }
