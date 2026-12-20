import hashlib
from io import BytesIO

import pytest

from worldcore.justice_pdf_parser import (
    JusticePDFParserError,
    parse_justice_pdf_document,
)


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
