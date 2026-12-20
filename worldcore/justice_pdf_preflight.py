"""Bounded PDF container preflight; intentionally not a PDF text parser.

This module performs only shallow byte-level checks. It does not decompress
streams, resolve xref tables, inspect object graphs, detect all active content,
or extract text. A positive result is only a candidate for a separately
reviewed PDF parser and must not satisfy identity verification.
"""
from __future__ import annotations

import hashlib
from typing import Any


class JusticePDFPreflightError(ValueError):
    """Raised when a PDF candidate fails bounded container preflight."""


def preflight_justice_pdf(
    raw_body: bytes,
    content_type: str,
    *,
    max_bytes: int = 32 * 1024 * 1024,
    header_search_bytes: int = 1024,
    eof_search_bytes: int = 2048,
) -> dict[str, Any]:
    """Check a bounded PDF signature and EOF marker without parsing PDF objects."""
    if not isinstance(raw_body, bytes) or not raw_body:
        raise JusticePDFPreflightError("raw_body must be non-empty bytes")
    if not isinstance(content_type, str) or not content_type.strip():
        raise JusticePDFPreflightError("content_type is required")
    media_type = content_type.split(";", 1)[0].strip().lower()
    if media_type != "application/pdf":
        raise JusticePDFPreflightError("content type must be application/pdf")
    for name, value in (
        ("max_bytes", max_bytes),
        ("header_search_bytes", header_search_bytes),
        ("eof_search_bytes", eof_search_bytes),
    ):
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            raise JusticePDFPreflightError(f"{name} must be a positive integer")
    if len(raw_body) > max_bytes:
        raise JusticePDFPreflightError("PDF candidate exceeds byte limit")

    header_window = raw_body[: min(header_search_bytes, len(raw_body))]
    header_offset = header_window.find(b"%PDF-")
    if header_offset < 0:
        raise JusticePDFPreflightError("PDF header signature not found in bounded prefix")
    version_start = header_offset + len(b"%PDF-")
    version = raw_body[version_start : version_start + 3]
    if (
        len(version) != 3
        or version[0:1] not in b"123"
        or version[1:2] != b"."
        or version[2:3] not in b"0123456789"
    ):
        raise JusticePDFPreflightError("PDF version marker is malformed or unsupported")

    eof_window = raw_body[-min(eof_search_bytes, len(raw_body)) :]
    if b"%%EOF" not in eof_window:
        raise JusticePDFPreflightError("PDF EOF marker not found near end of bounded body")

    return {
        "preflight_schema": "justice_pdf_preflight_v1",
        "status": "pdf_container_candidate_pending_parser",
        "content_type": media_type,
        "pdf_version_marker": version.decode("ascii"),
        "pdf_header_offset": header_offset,
        "raw_body_bytes": len(raw_body),
        "raw_body_sha256": hashlib.sha256(raw_body).hexdigest(),
        "object_graph_inspected": False,
        "streams_decompressed": False,
        "encryption_status": "unknown",
        "active_content_status": "unknown",
        "text_extraction_performed": False,
        "identity_verification_allowed": False,
        "canonical_record_promotion_allowed": False,
        "legal_reuse_approved": False,
    }
