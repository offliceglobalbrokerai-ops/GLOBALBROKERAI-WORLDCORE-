import hashlib
import json

import pytest

from worldcore.justice_detail_probe import JusticeRawDetailResponse
from worldcore.justice_identity_pipeline import evaluate_daily_decision_detail
from worldcore.justice_json_parser import parse_justice_json_document
from worldcore.justice_html_parser import parse_justice_html_document


URI = (
    "https://rozhodnuti.justice.cz/api/finaldoc/"
    "1d6380c9-0364-498a-b494-d162a90121cb"
)
BODY = b"%PDF-1.7 synthetic test body"
DAILY = {
    "soud": "Okresní soud v Mostě",
    "jednaciCislo": "14 C 263/2020-19",
    "datumVydani": "2020-09-22",
    "odkaz": URI,
}


def response(body=BODY, status=200, content_type="application/pdf", requested=URI, final=URI):
    return JusticeRawDetailResponse(
        requested_uri=requested,
        final_uri=final,
        status_code=status,
        content_type=content_type,
        etag=None,
        last_modified=None,
        retrieved_at_utc="2026-12-20T12:00:00+00:00",
        raw_body=body,
        response_headers=(("Content-Type", content_type),),
        raw_response_sha256=hashlib.sha256(body).hexdigest(),
    )


def parser_text(identifier_label="Číslo jednací"):
    return (
        "Soud: Okresní soud v Mostě\n"
        f"{identifier_label}: 14 C 263/2020-19\n"
        "Datum vydání: 2020-09-22\n"
        "Rozsudek\n"
    )


def run(text=None, detail=None):
    return evaluate_daily_decision_detail(
        DAILY,
        detail or response(),
        parser_text=text or parser_text(),
        parser_id="fixture-parser",
        parser_version="1.0",
        observed_at_utc="2026-12-20T12:30:00Z",
    )


def test_complete_evidence_reaches_human_review_only():
    result = run()
    assert result["pipeline_status"] == "identity_ready_for_human_review"
    assert result["canonical_mapping_gate_passed"] is True
    assert result["canonical_record_promotion_allowed"] is False
    assert result["legal_reuse_approved"] is False
    assert result["persistence_performed"] is False
    assert result["network_request_performed"] is False


def test_incomplete_parser_output_enters_quarantine():
    result = run(text="Soud: Okresní soud v Mostě\n")
    assert result["pipeline_status"] == "quarantined"
    assert result["quarantine_record"]["status"] == "quarantined"
    assert result["canonical_record_promotion_allowed"] is False


def test_daily_detail_uri_mismatch_is_quarantined():
    other = URI.replace(
        "1d6380c9-0364-498a-b494-d162a90121cb",
        "48aaa8f4-a7d9-4a23-816d-61dd6f2cf7d2",
    )
    result = run(detail=response(requested=other, final=other))
    assert result["pipeline_status"] == "quarantined"
    assert "identity_mismatch" in result["quarantine_record"]["reasons"]


def test_non_200_detail_is_quarantined():
    result = run(detail=response(status=404))
    assert result["pipeline_status"] == "quarantined"
    assert result["verification_result"]["checks"]["detail_http_status"] == "non_200"


def test_duplicate_document_is_quarantined():
    existing = [{
        "quarantine_record_id": "existing-record",
        "source_body_sha256": hashlib.sha256(BODY).hexdigest(),
        "source_record_fingerprint_sha256": "0" * 64,
    }]
    result = evaluate_daily_decision_detail(
        DAILY,
        response(),
        parser_text=parser_text(),
        parser_id="fixture-parser",
        parser_version="1.0",
        observed_at_utc="2026-12-20T12:30:00Z",
        existing_quarantine_records=existing,
    )
    assert result["pipeline_status"] == "quarantined"
    assert "duplicate_body" in result["quarantine_record"]["reasons"]


def test_different_document_with_same_case_number_is_not_duplicate():
    changed_body = b"different raw decision bytes"
    result = run(detail=response(body=changed_body))
    assert result["duplicate_assessment"]["duplicate_body"] is False
    assert result["duplicate_assessment"]["duplicate_source_record"] is False


def test_json_parser_output_reaches_identity_human_review_gate():
    raw = json.dumps({
        "court": "Okresní soud v Mostě",
        "identifier": "14 C 263/2020-19",
        "date": "2020-09-22",
        "kind": "judgment",
    }, ensure_ascii=False).encode("utf-8")
    parsed = parse_justice_json_document(
        raw,
        "application/json",
        field_paths={
            "court_name_original": "/court",
            "docket_number": "/identifier",
            "decision_date": "/date",
            "decision_type": "/kind",
        },
    )
    result = run(
        text=parsed["extracted_text"],
        detail=response(body=raw, content_type="application/json"),
    )
    assert result["pipeline_status"] == "identity_ready_for_human_review"
    assert result["canonical_record_promotion_allowed"] is False
    assert result["legal_reuse_approved"] is False


def test_html_parser_output_is_quarantined_by_current_html_media_gate():
    raw = (
        "<p>Soud: Okresní soud v Mostě</p>"
        "<p>Číslo jednací: 14 C 263/2020-19</p>"
        "<p>Datum vydání: 2020-09-22</p>"
        "<p>Rozsudek</p>"
    ).encode("utf-8")
    parsed = parse_justice_html_document(raw, "text/html")
    result = run(
        text=parsed["extracted_text"],
        detail=response(body=raw, content_type="text/html"),
    )
    assert result["pipeline_status"] == "quarantined"
    assert result["canonical_record_promotion_allowed"] is False



def test_pdf_parser_adapter_binds_output_into_identity_review(monkeypatch):
    import worldcore.justice_pdf_parser as pdf_parser

    raw = b"%PDF-1.4 synthetic bytes"
    parsed_text = parser_text()

    def fake_parse(body, content_type, **kwargs):
        return {
            "parser_schema": "justice_pdf_text_extraction_v1",
            "status": "pdf_text_extracted_candidate",
            "content_type": "application/pdf",
            "raw_body_bytes": len(body),
            "raw_body_sha256": hashlib.sha256(body).hexdigest(),
            "extracted_text": parsed_text,
            "extracted_text_sha256": hashlib.sha256(parsed_text.encode("utf-8")).hexdigest(),
            "parser_id": "pypdf",
            "parser_version": "test-version",
            "page_count": 1,
            "ocr_performed": False,
            "raw_source_modified": False,
            "canonical_record_promotion_allowed": False,
            "legal_reuse_approved": False,
            "active_content_status": "unknown",
            "process_isolation_enforced": False,
        }

    monkeypatch.setattr(pdf_parser, "parse_justice_pdf_document", fake_parse)
    # Patch the lazily imported function at its defining module before call.
    import worldcore.justice_identity_pipeline as pipeline
    monkeypatch.setattr(pipeline, "parse_justice_pdf_document", fake_parse, raising=False)
    result = pipeline.evaluate_pdf_daily_decision_detail(
        DAILY,
        response(body=raw),
        observed_at_utc="2026-12-20T12:45:00Z",
    )
    assert result["pipeline_status"] == "identity_ready_for_human_review"
    assert result["format_parser"]["parser_id"] == "pypdf"
    assert result["format_parser"]["raw_body_sha256"] == hashlib.sha256(raw).hexdigest()
    assert result["canonical_record_promotion_allowed"] is False
    assert result["legal_reuse_approved"] is False


def test_pdf_parser_adapter_rejects_parser_raw_hash_mismatch(monkeypatch):
    import worldcore.justice_pdf_parser as pdf_parser
    import worldcore.justice_identity_pipeline as pipeline

    raw = b"%PDF-1.4 synthetic bytes"
    parsed_text = parser_text()

    def fake_parse(body, content_type, **kwargs):
        return {
            "parser_schema": "justice_pdf_text_extraction_v1",
            "status": "pdf_text_extracted_candidate",
            "content_type": "application/pdf",
            "raw_body_bytes": len(body),
            "raw_body_sha256": "0" * 64,
            "extracted_text": parsed_text,
            "extracted_text_sha256": hashlib.sha256(parsed_text.encode("utf-8")).hexdigest(),
            "parser_id": "pypdf",
            "parser_version": "test-version",
            "page_count": 1,
            "ocr_performed": False,
            "raw_source_modified": False,
            "canonical_record_promotion_allowed": False,
            "legal_reuse_approved": False,
            "active_content_status": "unknown",
            "process_isolation_enforced": False,
        }

    monkeypatch.setattr(pdf_parser, "parse_justice_pdf_document", fake_parse)
    monkeypatch.setattr(pipeline, "parse_justice_pdf_document", fake_parse, raising=False)
    result = pipeline.evaluate_pdf_daily_decision_detail(
        DAILY,
        response(body=raw),
        observed_at_utc="2026-12-20T12:45:00Z",
    )
    assert result["pipeline_status"] == "quarantined"
    assert "pdf_parser_failure" in result["quarantine_record"]["reasons"]
    assert result["canonical_record_promotion_allowed"] is False


def test_pdf_parser_adapter_quarantines_malformed_pdf():
    from worldcore.justice_identity_pipeline import evaluate_pdf_daily_decision_detail

    raw = b"%PDF-1.4\nnot a valid object graph\n%%EOF"
    result = evaluate_pdf_daily_decision_detail(
        DAILY,
        response(body=raw),
        observed_at_utc="2026-12-20T12:45:00Z",
    )
    assert result["pipeline_status"] == "quarantined"
    assert result["format_parser"]["status"] == "parser_failed"
    assert "pdf_parser_failure" in result["quarantine_record"]["reasons"]
    assert result["canonical_record_promotion_allowed"] is False



def test_archive_and_pdf_pipeline_reads_back_and_binds_archive(tmp_path):
    from worldcore.justice_identity_pipeline import archive_and_evaluate_pdf_daily_decision_detail

    raw = b"%PDF-1.4 malformed but archived\n%%EOF"
    result = archive_and_evaluate_pdf_daily_decision_detail(
        DAILY, response(body=raw), archive_root=tmp_path,
        batch_id="batch-pdf-01",
        item_id="1d6380c9-0364-498a-b494-d162a90121cb",
        observed_at_utc="2026-12-20T13:00:00Z",
    )
    assert result["archive_verification"]["status"] == "persisted_and_read_back_verified"
    assert result["archive_verification"]["raw_body_sha256"] == hashlib.sha256(raw).hexdigest()
    assert result["persistence_performed"] is True
    assert result["pipeline_status"] == "quarantined"
    assert result["canonical_record_promotion_allowed"] is False
    assert result["legal_reuse_approved"] is False


def test_archive_and_pdf_pipeline_refuses_tampered_archived_body(tmp_path, monkeypatch):
    import worldcore.justice_raw_archive as archive
    from pathlib import Path
    from worldcore.justice_identity_pipeline import (
        JusticeIdentityPipelineError, archive_and_evaluate_pdf_daily_decision_detail,
    )
    original = archive.persist_raw_detail_response

    def persist_then_tamper(*args, **kwargs):
        receipt = original(*args, **kwargs)
        Path(receipt["raw_response_file"]).write_bytes(b"tampered after archive")
        return receipt

    monkeypatch.setattr(archive, "persist_raw_detail_response", persist_then_tamper)
    with pytest.raises(JusticeIdentityPipelineError, match="archived raw bytes differ"):
        archive_and_evaluate_pdf_daily_decision_detail(
            DAILY, response(body=b"%PDF-1.4 original"), archive_root=tmp_path,
            batch_id="batch-pdf-02",
            item_id="1d6380c9-0364-498a-b494-d162a90121cb",
            observed_at_utc="2026-12-20T13:00:00Z",
        )
