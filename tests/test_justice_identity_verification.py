import hashlib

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
DAILY = {
    "soud": "Okresní soud v Mostě",
    "jednaciCislo": "14 C 263/2020-19",
    "datumVydani": "2020-09-22",
    "odkaz": URI,
}


def response(body=b"%PDF-1.7\x00raw", status=200, requested=URI, final=URI):
    return JusticeRawDetailResponse(
        requested_uri=requested,
        final_uri=final,
        status_code=status,
        content_type="application/pdf",
        etag=None,
        last_modified=None,
        retrieved_at_utc="2026-12-20T12:00:00+00:00",
        raw_body=body,
        response_headers=(("Content-Type", "application/pdf"),),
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
        "extraction_source_body_sha256": hashlib.sha256(b"%PDF-1.7\\x00raw").hexdigest(),
    }
    result.update(changes)
    return result


def test_missing_detail_metadata_blocks_canonical_promotion():
    result = verify_detail_identity(DAILY, response())
    assert result["verification_status"] == "blocked_pending_identity_evidence"
    assert result["canonical_mapping_gate_passed"] is False
    assert result["canonical_record_promotion_allowed"] is False
    assert result["source_identifier_classification"] == "unverified"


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


@pytest.mark.parametrize("changes,key", [
    ({"court_name_original": "Krajský soud v Ústí nad Labem"}, "court_identity"),
    ({"source_identifier_raw": "14 C 263/2020-20"}, "source_identifier_identity"),
    ({"decision_date": "2020-09-23"}, "decision_date_identity"),
    ({"decision_type": "unknown"}, "decision_type"),
    ({"source_identifier_classification": "unknown"}, "source_identifier_classification"),
    ({"extraction_source_body_sha256": "0" * 64}, "extraction_body_binding"),
    ({"extraction_status": "partial"}, "detail_extraction_status"),
])
def test_any_identity_mismatch_or_unsupported_type_blocks_promotion(changes, key):
    result = verify_detail_identity(
        DAILY, response(), extracted_detail_metadata=metadata(**changes)
    )
    assert result["checks"][key] in {"mismatch", "unsupported"}
    assert result["canonical_record_promotion_allowed"] is False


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
