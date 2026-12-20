"""Bounded text extraction from PDF court-decision candidates using pypdf.

The caller must preserve the exact raw response bytes before invoking this
adapter. This module never writes or modifies the source PDF, performs no OCR,
and does not authorize identity promotion or legal reuse.
"""
from __future__ import annotations

import hashlib
from io import BytesIO
from typing import Any

from worldcore.justice_pdf_preflight import preflight_justice_pdf


class JusticePDFParserError(ValueError):
    """Raised when a PDF cannot be safely processed within configured limits."""


def parse_justice_pdf_document(
    raw_body: bytes,
    content_type: str,
    *,
    max_bytes: int = 32 * 1024 * 1024,
    max_pages: int = 500,
    max_page_chars: int = 250_000,
    max_total_chars: int = 2_000_000,
) -> dict[str, Any]:
    """Extract page text from an unencrypted PDF with explicit resource bounds.

    The parser is intentionally lazy-loaded as an optional dependency. Encrypted,
    malformed, unsupported, oversized, or over-limit PDFs fail closed. CPU and
    memory isolation still require an external process/container supervisor.
    """
    if not isinstance(raw_body, bytes) or not raw_body:
        raise JusticePDFParserError("raw_body must be non-empty bytes")
    if not isinstance(content_type, str) or not content_type.strip():
        raise JusticePDFParserError("content_type is required")
    media_type = content_type.split(";", 1)[0].strip().lower()
    if media_type != "application/pdf":
        raise JusticePDFParserError("content type must be application/pdf")

    for name, value in (
        ("max_bytes", max_bytes),
        ("max_pages", max_pages),
        ("max_page_chars", max_page_chars),
        ("max_total_chars", max_total_chars),
    ):
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            raise JusticePDFParserError(f"{name} must be a positive integer")
    if len(raw_body) > max_bytes:
        raise JusticePDFParserError("PDF exceeds byte limit")

    try:
        container_preflight = preflight_justice_pdf(
            raw_body, media_type, max_bytes=max_bytes
        )
    except ValueError as exc:
        raise JusticePDFParserError(f"PDF container preflight failed: {exc}") from exc

    try:
        from pypdf import PdfReader, __version__ as pypdf_version
    except ImportError as exc:
        raise JusticePDFParserError(
            "optional dependency missing; install globalbrokerai-worldcore[justice-pdf]"
        ) from exc

    try:
        reader = PdfReader(BytesIO(raw_body), strict=True)
        if reader.is_encrypted:
            raise JusticePDFParserError("encrypted PDFs are quarantined; password use is disabled")
        page_count = len(reader.pages)
        if page_count < 1:
            raise JusticePDFParserError("PDF contains no pages")
        if page_count > max_pages:
            raise JusticePDFParserError("PDF exceeds page-count limit")

        pages: list[dict[str, Any]] = []
        text_parts: list[str] = []
        total_chars = 0
        cursor = 0
        for page_number, page in enumerate(reader.pages, start=1):
            page_text = page.extract_text()
            if page_text is None:
                page_text = ""
            if not isinstance(page_text, str):
                raise JusticePDFParserError("PDF page returned non-text extraction output")
            if len(page_text) > max_page_chars:
                raise JusticePDFParserError("PDF page exceeds extracted-text limit")
            total_chars += len(page_text)
            if total_chars > max_total_chars:
                raise JusticePDFParserError("PDF exceeds total extracted-text limit")

            start = cursor
            text_parts.append(page_text)
            cursor += len(page_text)
            end = cursor
            pages.append({
                "page_number": page_number,
                "text": page_text,
                "text_start": start,
                "text_end": end,
                "text_length": len(page_text),
            })
            if page_number < page_count:
                cursor += 1

        extracted_text = "\n".join(text_parts)
    except JusticePDFParserError:
        raise
    except Exception as exc:
        raise JusticePDFParserError(
            f"PDF parsing or text extraction failed: {type(exc).__name__}"
        ) from exc

    raw_sha256 = hashlib.sha256(raw_body).hexdigest()
    text_sha256 = hashlib.sha256(extracted_text.encode("utf-8")).hexdigest()
    return {
        "parser_schema": "justice_pdf_text_extraction_v1",
        "parser_id": "pypdf",
        "parser_version": str(pypdf_version),
        "status": "pdf_text_extracted_candidate",
        "content_type": media_type,
        "container_preflight_status": container_preflight["status"],
        "pdf_version_marker": container_preflight["pdf_version_marker"],
        "raw_body_bytes": len(raw_body),
        "raw_body_sha256": raw_sha256,
        "extracted_text": extracted_text,
        "extracted_text_sha256": text_sha256,
        "page_count": page_count,
        "pages": pages,
        "ocr_performed": False,
        "encrypted_pdf": False,
        "active_content_status": "unknown",
        "raw_source_modified": False,
        "source_byte_offsets_available": False,
        "extraction_offsets": "page_text_character_offsets",
        "identity_verification_allowed": False,
        "canonical_record_promotion_allowed": False,
        "legal_reuse_approved": False,
        "process_isolation_enforced": False,
    }
