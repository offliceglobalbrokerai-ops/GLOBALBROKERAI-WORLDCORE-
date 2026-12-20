import hashlib

import pytest

from worldcore.justice_identity_candidate_extractor import (
    JusticeIdentityCandidateExtractionError,
    extract_identity_candidates,
)


def extract(text, body=b"raw-document", content_type="application/pdf"):
    return extract_identity_candidates(
        raw_body=body,
        content_type=content_type,
        extracted_text=text,
        extractor_id="fixture-parser",
        extractor_version="1.0",
    )


def test_extracts_only_explicitly_labelled_identity_candidates():
    text = (
        "Okresní soud v Mostě\\n"
        "Soud: Okresní soud v Mostě\\n"
        "Spisová značka: 14 C 263/2020\\n"
        "Datum vydání: 22. 9. 2020\\n"
        "Rozsudek\\n"
    )
    result = extract(text)
    assert result["extraction_status"] == "candidate_complete"
    assert result["candidates"]["court_name_original"] == "Okresní soud v Mostě"
    assert result["candidates"]["case_file_number"] == "14 C 263/2020"
    assert result["candidates"]["decision_date"] == "2020-09-22"
    assert result["candidates"]["decision_type"] == "judgment"
    assert result["candidates"]["source_identifier_classification"] == "spisova_znacka"
    assert result["source_identifier_classification"] == "unverified"
    assert result["canonical_record_promotion_allowed"] is False
    assert result["raw_body_sha256"] == hashlib.sha256(b"raw-document").hexdigest()
    evidence = result["evidence"]["case_file_number"][0]
    assert text[evidence["start"]:evidence["end"]] == "14 C 263/2020"


def test_distinguishes_docket_number_from_case_file_number():
    result = extract(
        "Soud: Okresní soud v Mostě\\n"
        "Číslo jednací: 14 C 263/2020-19\\n"
        "Datum vydání: 2020-09-22\\n"
        "Usnesení\\n"
    )
    assert result["candidates"]["docket_number"] == "14 C 263/2020-19"
    assert "case_file_number" not in result["candidates"]
    assert result["candidates"]["source_identifier_classification"] == "cislo_jednaci"


def test_quarantines_conflicting_identifier_labels():
    result = extract(
        "Soud: Okresní soud v Mostě\\n"
        "Spisová značka: 14 C 263/2020\\n"
        "Číslo jednací: 14 C 263/2020-19\\n"
        "Datum vydání: 2020-09-22\\n"
        "Rozsudek\\n"
    )
    assert result["extraction_status"] == "quarantined"
    assert result["field_status"]["source_identifier_classification"] == "ambiguous_both_labels_present"
    assert "identifier_labels_conflict" in result["quarantine_reasons"]


def test_quarantines_missing_or_ambiguous_court_and_date():
    result = extract(
        "Soud: Okresní soud v Mostě\\n"
        "Soud: Krajský soud v Ústí nad Labem\\n"
        "Spisová značka: 14 C 263/2020\\n"
        "Rozsudek\\n"
    )
    assert result["extraction_status"] == "quarantined"
    assert result["field_status"]["court_name_original"] == "ambiguous_multiple_matches"
    assert result["field_status"]["decision_date"] == "missing"


def test_invalid_date_is_not_promoted_as_candidate():
    result = extract(
        "Soud: Okresní soud v Mostě\\n"
        "Spisová značka: 14 C 263/2020\\n"
        "Datum vydání: 31. 2. 2020\\n"
        "Rozsudek\\n"
    )
    assert "decision_date" not in result["candidates"]
    assert result["field_status"]["decision_date"] == "invalid"
    assert result["extraction_status"] == "quarantined"


@pytest.mark.parametrize("kwargs", [
    {"raw_body": b"", "content_type": "application/pdf", "extracted_text": "text"},
    {"raw_body": b"raw", "content_type": "", "extracted_text": "text"},
    {"raw_body": b"raw", "content_type": "image/png", "extracted_text": "text"},
    {"raw_body": b"raw", "content_type": "application/pdf", "extracted_text": ""},
])
def test_rejects_missing_or_unsupported_parser_inputs(kwargs):
    with pytest.raises(JusticeIdentityCandidateExtractionError):
        extract_identity_candidates(
            **kwargs, extractor_id="parser", extractor_version="1"
        )


def test_rejects_oversized_extracted_text():
    with pytest.raises(JusticeIdentityCandidateExtractionError, match="size limit"):
        extract_identity_candidates(
            raw_body=b"raw", content_type="application/pdf",
            extracted_text="x" * 2_000_001,
            extractor_id="parser", extractor_version="1",
        )


def test_multiple_decision_type_labels_are_ambiguous():
    result = extract(
        "Soud: Okresní soud v Mostě\\n"
        "Spisová značka: 14 C 263/2020\\n"
        "Datum vydání: 2020-09-22\\n"
        "Rozsudek\\nUsnesení\\n"
    )
    assert result["field_status"]["decision_type"] == "ambiguous_multiple_matches"
    assert result["extraction_status"] == "quarantined"
