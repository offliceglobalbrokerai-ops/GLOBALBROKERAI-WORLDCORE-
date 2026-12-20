import copy
import json

import pytest

from worldcore.court_decision_schema_validator import (
    DEFAULT_SCHEMA_PATH,
    CourtDecisionSchemaError,
    validate_court_decision_candidate,
)


def valid_candidate():
    return {
        "schema_version": "2.0.0",
        "canonical_record_id": "candidate:test:001",
        "record_type": "court_decision",
        "jurisdiction": {
            "jurisdiction_id": "CZ",
            "country_code": "CZ",
            "legal_system_scope": "national",
            "valid_at_decision_date": True,
        },
        "court": {
            "court_id": None,
            "court_version_id": None,
            "name_original": "Okresní soud v Mostě",
            "court_level": "unknown",
            "identity_status": "unknown",
            "predecessor_court_ids": [],
            "successor_court_ids": [],
        },
        "source_identity": {
            "source_registry_id": "justice-cz-opendata",
            "source_record_id": "source:001",
            "source_detail_id": None,
            "source_identifier_raw": "14 C 263/2020-19",
            "source_identifier_field": "jednaciCislo",
            "source_identifier_declared_label": "Spisová značka",
            "identifier_classification": None,
            "identifier_classification_status": "unverified",
            "case_file_number": None,
            "docket_number": None,
            "other_identifiers": [],
        },
        "decision": {
            "decision_date": "2020-09-22",
            "decision_type": "unknown",
            "decision_type_source_raw": None,
            "review_stage": "unknown",
            "language": "cs",
        },
        "provenance": {
            "source_uri": "https://rozhodnuti.justice.cz/",
            "retrieved_at": "2026-12-20T12:00:00+00:00",
            "source_record_fingerprint_sha256": None,
            "detail_body_sha256": None,
            "extractor_id": None,
            "extractor_version": None,
            "extraction_status": "not_started",
            "evidence_status": "source_metadata_only",
        },
        "procedural_links": [],
        "verification": {
            "identity_status": "blocked",
            "canonical_mapping_status": "blocked",
            "promotion_status": "not_eligible",
            "checks": [],
        },
        "rights": {
            "access_status": "unknown",
            "reuse_status": "unknown",
            "redistribution_status": "unknown",
            "ai_training_status": "unknown",
            "privacy_review_status": "pending",
        },
    }


def test_default_schema_is_valid_json_and_draft_2020_12():
    schema = json.loads(DEFAULT_SCHEMA_PATH.read_text(encoding="utf-8"))
    assert schema["$schema"].endswith("/2020-12/schema")
    assert schema["properties"]["schema_version"]["const"] == "2.0.0"


def test_minimal_evidence_preserving_candidate_passes_structure_only():
    result = validate_court_decision_candidate(valid_candidate())
    assert result["valid"] is True
    assert result["promotion_allowed"] is False
    assert result["errors"] == []


@pytest.mark.parametrize("field", [
    "jurisdiction", "court", "source_identity", "decision",
    "provenance", "procedural_links", "verification", "rights",
])
def test_missing_required_section_is_rejected(field):
    record = valid_candidate()
    del record[field]
    result = validate_court_decision_candidate(record)
    assert result["valid"] is False
    assert result["promotion_allowed"] is False


def test_unclassified_source_identifier_must_not_be_copied_to_canonical_number():
    record = valid_candidate()
    record["source_identity"]["case_file_number"] = "14 C 263/2020-19"
    result = validate_court_decision_candidate(record)
    assert result["valid"] is False


def test_verified_case_file_classification_requires_case_file_number():
    record = valid_candidate()
    record["source_identity"].update({
        "identifier_classification": "spisova_znacka",
        "identifier_classification_status": "verified",
    })
    result = validate_court_decision_candidate(record)
    assert result["valid"] is False


def test_verified_docket_classification_requires_docket_number():
    record = valid_candidate()
    record["source_identity"].update({
        "identifier_classification": "cislo_jednaci",
        "identifier_classification_status": "reviewed",
    })
    result = validate_court_decision_candidate(record)
    assert result["valid"] is False


def test_procedural_link_requires_target_and_evidence():
    record = valid_candidate()
    record["procedural_links"] = [{"relation_type": "appeal_of"}]
    result = validate_court_decision_candidate(record)
    assert result["valid"] is False


def test_invalid_hash_is_rejected():
    record = valid_candidate()
    record["provenance"]["detail_body_sha256"] = "not-a-sha256"
    result = validate_court_decision_candidate(record)
    assert result["valid"] is False


def test_approved_promotion_is_rejected_by_this_validator():
    record = valid_candidate()
    record["verification"]["promotion_status"] = "approved"
    result = validate_court_decision_candidate(record)
    assert result["valid"] is False
    assert result["promotion_allowed"] is False
    assert any("separate authorization workflow" in item["message"]
               for item in result["errors"])


def test_non_object_record_fails_closed():
    result = validate_court_decision_candidate(["not", "an", "object"])
    assert result["valid"] is False
    assert result["promotion_allowed"] is False


def test_missing_schema_raises_explicit_error(tmp_path):
    with pytest.raises(CourtDecisionSchemaError):
        validate_court_decision_candidate(
            valid_candidate(), schema_path=tmp_path / "missing.json"
        )


def test_machine_classified_identifier_cannot_populate_canonical_number():
    record = valid_candidate()
    record["source_identity"].update({
        "identifier_classification": "spisova_znacka",
        "identifier_classification_status": "machine_classified",
        "case_file_number": "14 C 263/2020-19",
    })
    result = validate_court_decision_candidate(record)
    assert result["valid"] is False


def test_reviewed_case_file_number_can_pass_structural_validation():
    record = valid_candidate()
    record["source_identity"].update({
        "identifier_classification": "spisova_znacka",
        "identifier_classification_status": "reviewed",
        "case_file_number": "14 C 263/2020-19",
    })
    result = validate_court_decision_candidate(record)
    assert result["valid"] is True
    assert result["promotion_allowed"] is False


def test_reviewed_docket_number_can_pass_structural_validation():
    record = valid_candidate()
    record["source_identity"].update({
        "identifier_classification": "cislo_jednaci",
        "identifier_classification_status": "verified",
        "docket_number": "14 C 263/2020-19",
    })
    result = validate_court_decision_candidate(record)
    assert result["valid"] is True
    assert result["promotion_allowed"] is False


def test_non_mapping_verification_payload_is_reported_not_crashed():
    record = valid_candidate()
    record["verification"] = "invalid"
    result = validate_court_decision_candidate(record)
    assert result["valid"] is False
    assert result["promotion_allowed"] is False
