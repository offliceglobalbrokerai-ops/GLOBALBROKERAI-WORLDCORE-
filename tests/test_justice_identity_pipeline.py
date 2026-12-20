import hashlib
import json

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
