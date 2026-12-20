import hashlib

import pytest

from worldcore.justice_pdf_preflight import (
    JusticePDFPreflightError,
    preflight_justice_pdf,
)


def test_pdf_container_candidate_records_version_and_exact_body_hash():
    body = b"%PDF-1.7\n1 0 obj<<>>endobj\n%%EOF"
    result = preflight_justice_pdf(body, "application/pdf")
    assert result["status"] == "pdf_container_candidate_pending_parser"
    assert result["pdf_version_marker"] == "1.7"
    assert result["raw_body_sha256"] == hashlib.sha256(body).hexdigest()
    assert result["identity_verification_allowed"] is False
    assert result["canonical_record_promotion_allowed"] is False


def test_header_can_follow_bounded_leading_bytes():
    body = b"\xef\xbb\xbf%PDF-1.4\n%%EOF"
    result = preflight_justice_pdf(body, "application/pdf")
    assert result["pdf_header_offset"] == 3


@pytest.mark.parametrize("body", [
    b"not a pdf",
    b"%PDF-9.9\n%%EOF",
    b"%PDF-1.7\nno eof marker",
    b"%PDF-1.7\n" + b"x" * 3000,
])
def test_invalid_or_incomplete_pdf_candidates_are_rejected(body):
    with pytest.raises(JusticePDFPreflightError):
        preflight_justice_pdf(body, "application/pdf")


def test_wrong_media_type_and_size_limit_are_rejected():
    body = b"%PDF-1.7\n%%EOF"
    with pytest.raises(JusticePDFPreflightError):
        preflight_justice_pdf(body, "text/html")
    with pytest.raises(JusticePDFPreflightError):
        preflight_justice_pdf(body, "application/pdf", max_bytes=4)


def test_invalid_limit_configuration_is_rejected():
    with pytest.raises(JusticePDFPreflightError):
        preflight_justice_pdf(b"%PDF-1.7\n%%EOF", "application/pdf",
                              header_search_bytes=True)
