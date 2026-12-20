import hashlib
from io import BytesIO

import pytest

from worldcore.justice_pdf_parser import (
    JusticePDFParserError,
    parse_justice_pdf_document,
)
from worldcore.justice_identity_candidate_extractor import extract_identity_candidates


def make_pdf(text="Court decision text"):
    stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode("ascii")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length " + str(len(stream)).encode("ascii") + b" >>\nstream\n"
        + stream + b"\nendstream",
    ]
    body = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for index, obj in enumerate(objects, start=1):
        offsets.append(len(body))
        body.extend(f"{index} 0 obj\n".encode("ascii"))
        body.extend(obj)
        body.extend(b"\nendobj\n")
    xref_offset = len(body)
    body.extend(f"xref\n0 {len(offsets)}\n".encode("ascii"))
    body.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        body.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    body.extend(
        f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\n"
        f"startxref\n{xref_offset}\n%%EOF\n".encode("ascii")
    )
    return bytes(body)


def test_pdf_text_extraction_binds_pages_to_exact_raw_body():
    pytest.importorskip("pypdf")
    body = make_pdf()
    result = parse_justice_pdf_document(body, "application/pdf")
    assert result["status"] == "pdf_text_extracted_candidate"
    assert result["raw_body_sha256"] == hashlib.sha256(body).hexdigest()
    assert result["container_preflight_status"] == "pdf_container_candidate_pending_parser"
    assert result["pdf_version_marker"] == "1.4"
    assert result["page_count"] == 1
    assert "Court decision text" in result["extracted_text"]
    assert result["pages"][0]["page_number"] == 1
    assert result["pages"][0]["text_start"] == 0
    assert result["ocr_performed"] is False
    assert result["raw_source_modified"] is False
    assert result["canonical_record_promotion_allowed"] is False
    assert result["legal_reuse_approved"] is False


def test_pdf_parser_rejects_wrong_media_type_and_missing_preflight_markers():
    with pytest.raises(JusticePDFParserError):
        parse_justice_pdf_document(b"%PDF-1.4\n%%EOF", "text/html")
    with pytest.raises(JusticePDFParserError):
        parse_justice_pdf_document(b"not a pdf", "application/pdf")


def test_pdf_parser_rejects_invalid_resource_limits():
    body = b"%PDF-1.4\n%%EOF"
    with pytest.raises(JusticePDFParserError):
        parse_justice_pdf_document(body, "application/pdf", max_pages=True)
    with pytest.raises(JusticePDFParserError):
        parse_justice_pdf_document(body, "application/pdf", max_bytes=4)


def test_pdf_parser_rejects_malformed_pdf():
    pytest.importorskip("pypdf")
    with pytest.raises(JusticePDFParserError):
        parse_justice_pdf_document(
            b"%PDF-1.4\nnot a valid object graph\n%%EOF",
            "application/pdf",
        )


def test_encrypted_pdf_is_quarantined_without_password_attempts():
    pypdf = pytest.importorskip("pypdf")
    writer = pypdf.PdfWriter()
    writer.add_blank_page(width=612, height=792)
    writer.encrypt("test-password")
    buffer = BytesIO()
    writer.write(buffer)
    body = buffer.getvalue()
    # Writer output contains the standard header and EOF markers.
    with pytest.raises(JusticePDFParserError, match="encrypted PDFs are quarantined"):
        parse_justice_pdf_document(body, "application/pdf")



def test_pdf_parser_output_binds_to_identity_candidate_extractor():
    pytest.importorskip("pypdf")
    body = make_pdf()
    parsed = parse_justice_pdf_document(body, "application/pdf")
    candidate = extract_identity_candidates(
        raw_body=body,
        content_type="application/pdf",
        extracted_text=parsed["extracted_text"],
        extractor_id=parsed["parser_id"],
        extractor_version=parsed["parser_version"],
    )
    assert parsed["raw_body_sha256"] == candidate["raw_body_sha256"]
    assert candidate["extraction_status"] == "quarantined"
    assert candidate["canonical_record_promotion_allowed"] is False


def test_pdf_parser_enforces_extracted_text_limits():
    pytest.importorskip("pypdf")
    body = make_pdf()
    with pytest.raises(JusticePDFParserError, match="page exceeds extracted-text limit"):
        parse_justice_pdf_document(body, "application/pdf", max_page_chars=5)
    with pytest.raises(JusticePDFParserError, match="total extracted-text limit"):
        parse_justice_pdf_document(body, "application/pdf", max_total_chars=5)
