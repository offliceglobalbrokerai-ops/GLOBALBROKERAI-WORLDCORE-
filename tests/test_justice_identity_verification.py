import hashlib
from dataclasses import replace

import pytest

from worldcore.justice_detail_probe import JusticeRawDetailResponse
from worldcore.justice_identity_verification import (
    JusticeIdentityVerificationError,
    verify_detail_identity,
)

URI = (
    "https://rozhodnuti.justice.cz/api/finaldoc/"
    "1d6380c9-0364-498a-b494-d162a90121cb"
)
BODY = b"%PDF-1.7\x00raw"
DAILY = {
    "soud": "Okresní soud v Mostě",
    "jednaciCislo": "14 C 263/2020-19",
    "datumVydani": "2020-09-22",
    "odkaz": URI,
}


def response(body=BODY, status=200, requested=URI, final=URI, content_type="application/pdf"):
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


def metadata(**changes):
    result = {
        "court_name_original": "Okresní soud v Mostě",
        "source_identifier_raw": "14 C 263/2020-19",
        "decision_date": "2020-09-22",
        "decision_type": "judgment",
        "source_identifier_classification": "spisova_znacka",
        "extraction_status": "complete",
        "extractor_id": "test-parser",
        "extractor_version": "1.0",
        "extraction_source_body_sha256": hashlib.sha256(BODY).hexdigest(),
    }
    result.update(changes)
    return result


def test_missing_detail_metadata_blocks_canonical_promotion():
    result = verify_detail_identity(DAILY, response())
    assert result["verification_status"] == "blocked_pending_identity_evidence"
    assert result["canonical_mapping_gate_passed"] is False
    assert result["canonical_record_promotion_allowed"] is False
    assert result["source_identifier_classification"] == "unverified"


@pytest.mark.parametrize("field,key", [
    ("court_name_original", "court_identity"),
    ("source_identifier_raw", "source_identifier_identity"),
    ("decision_date", "decision_date_identity"),
    ("decision_type", "decision_type"),
    ("source_identifier_classification", "source_identifier_classification"),
    ("extraction_status", "detail_extraction_status"),
    ("extractor_id", "detail_extractor_identity"),
    ("extractor_version", "detail_extractor_identity"),
    ("extraction_source_body_sha256", "extraction_body_binding"),
])
def test_missing_metadata_marks_the_corresponding_check(field, key):
    incomplete = metadata()
    incomplete.pop(field)
    result = verify_detail_identity(DAILY, response(), extracted_detail_metadata=incomplete)
    assert result["checks"][key] == "missing"
    assert result["canonical_mapping_gate_passed"] is False


def test_all_exact_identity_fields_allow_next_canonical_mapping_gate():
    result = verify_detail_identity(
        DAILY, response(), extracted_detail_metadata=metadata()
    )
    assert result["verification_status"] == "verified_identity_ready_for_canonical_mapping"
    assert result["canonical_mapping_gate_passed"] is True
    assert result["canonical_record_promotion_allowed"] is False
    assert result["checks"]["court_identity"] == "matched"
    assert result["checks"]["source_identifier_identity"] == "matched"
    assert result["checks"]["extraction_body_binding"] == "matched"
    assert result["checks"]["detail_extractor_identity"] == "matched"


@pytest.mark.parametrize("changes,key,expected", [
    ({"court_name_original": "Krajský soud v Ústí nad Labem"}, "court_identity", "mismatch"),
    ({"source_identifier_raw": "14 C 263/2020-20"}, "source_identifier_identity", "mismatch"),
    ({"decision_date": "2020-09-23"}, "decision_date_identity", "mismatch"),
    ({"decision_type": "unknown"}, "decision_type", "unsupported"),
    ({"source_identifier_classification": "unknown"}, "source_identifier_classification", "unsupported"),
    ({"extraction_source_body_sha256": "0" * 64}, "extraction_body_binding", "mismatch"),
    ({"extraction_status": "partial"}, "detail_extraction_status", "incomplete"),
])
def test_any_identity_mismatch_or_unsupported_type_blocks_promotion(changes, key, expected):
    result = verify_detail_identity(
        DAILY, response(), extracted_detail_metadata=metadata(**changes)
    )
    assert result["checks"][key] == expected
    assert result["canonical_record_promotion_allowed"] is False


def test_corrupt_raw_body_digest_blocks_promotion():
    captured = response()
    corrupted = replace(captured, raw_response_sha256="0" * 64)
    result = verify_detail_identity(
        DAILY, corrupted, extracted_detail_metadata=metadata()
    )
    assert result["checks"]["detail_body_sha256"] == "mismatch"
    assert result["canonical_mapping_gate_passed"] is False


@pytest.mark.parametrize("content_type", ["text/html", "", None])
def test_html_or_missing_content_type_blocks_promotion(content_type):
    result = verify_detail_identity(
        DAILY, response(content_type=content_type), extracted_detail_metadata=metadata()
    )
    assert result["checks"]["detail_content_type"] == "missing_or_html"
    assert result["canonical_mapping_gate_passed"] is False


def test_non_200_response_blocks_promotion():
    result = verify_detail_identity(
        DAILY, response(status=404), extracted_detail_metadata=metadata()
    )
    assert result["checks"]["detail_http_status"] == "non_200"
    assert result["canonical_mapping_gate_passed"] is False
    assert result["canonical_record_promotion_allowed"] is False


def test_detail_uri_must_match_daily_source_binding():
    other = URI.replace("1d6380c9-0364-498a-b494-d162a90121cb",
                        "48aaa8f4-a7d9-4a23-816d-61dd6f2cf7d2")
    result = verify_detail_identity(
        DAILY, response(requested=other, final=other),
        extracted_detail_metadata=metadata()
    )
    assert result["checks"]["detail_uri_binding"] == "mismatch"
    assert result["canonical_mapping_gate_passed"] is False
    assert result["canonical_record_promotion_allowed"] is False


def test_invalid_daily_record_fails_closed():
    with pytest.raises(JusticeIdentityVerificationError):
        verify_detail_identity({"soud": "Only court"}, response())


def test_candidate_extractor_output_flows_into_identity_verifier():
    from worldcore.justice_identity_candidate_extractor import (
        build_identity_verification_metadata,
        extract_identity_candidates,
    )

    parsed_text = (
        "Soud: Okresní soud v Mostě\\n"
        "Číslo jednací: 14 C 263/2020-19\\n"
        "Datum vydání: 2020-09-22\\n"
        "Rozsudek\\n"
    )
    candidates = extract_identity_candidates(
        raw_body=BODY,
        content_type="application/pdf",
        extracted_text=parsed_text,
        extractor_id="fixture-pdf-text",
        extractor_version="1.0",
    )
    adapted = build_identity_verification_metadata(candidates)
    result = verify_detail_identity(
        DAILY, response(), extracted_detail_metadata=adapted
    )
    assert adapted["source_identifier_raw"] == DAILY["jednaciCislo"]
    assert adapted["source_identifier_classification"] == "cislo_jednaci"
    assert result["checks"]["source_identifier_identity"] == "matched"
    assert result["checks"]["extraction_body_binding"] == "matched"
    assert result["canonical_record_promotion_allowed"] is False


def test_quarantined_candidate_adapter_cannot_satisfy_verification_gate():
    from worldcore.justice_identity_candidate_extractor import (
        build_identity_verification_metadata,
        extract_identity_candidates,
    )

    candidates = extract_identity_candidates(
        raw_body=BODY,
        content_type="application/pdf",
        extracted_text="Soud: Okresní soud v Mostě\\n",
        extractor_id="fixture-pdf-text",
        extractor_version="1.0",
    )
    adapted = build_identity_verification_metadata(candidates)
    result = verify_detail_identity(
        DAILY, response(), extracted_detail_metadata=adapted
    )
    assert adapted["extraction_status"] == "quarantined"
    assert result["checks"]["detail_extraction_status"] == "incomplete"
    assert result["canonical_mapping_gate_passed"] is False
    assert result["canonical_record_promotion_allowed"] is False
