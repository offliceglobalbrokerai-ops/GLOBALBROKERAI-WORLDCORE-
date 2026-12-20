import pytest

from worldcore.historical_case_register import (
    HistoricalCaseRegister,
    HistoricalCaseRegisterError,
)


def sample_case():
    return {
        "case_id": "CASE-TEST-1",
        "jurisdiction_id": "CZ",
        "court_id": "CZ-HIST-BOHEMIAN-LAND-COURT",
        "court_name_original": "Zemský soud",
        "case_type": "land",
        "case_title": "Spor o zápis pozemku",
        "date_from": "1400-01-01",
        "date_to": "1400-01-01",
        "date_precision": "day",
        "status": "decided",
        "access_status": "public",
        "source_ref": "SYNTHETIC-FIXTURE",
    }


def test_register_case_and_evidence():
    registry = HistoricalCaseRegister()
    try:
        assert registry.register_case(sample_case())["registered"] is True
        result = registry.add_evidence({
            "evidence_id": "EVID-1",
            "case_id": "CASE-TEST-1",
            "evidence_type": "published_edition",
            "evidence_status": "transcribed",
            "repository": "Test archive",
            "locator": "vol. 1, fol. 2",
        })
        assert result["registered"] is True
        assert registry.get_case("CASE-TEST-1")["evidence"][0]["evidence_id"] == "EVID-1"
    finally:
        pass


def test_rejects_day_precision_without_single_date():
    registry = HistoricalCaseRegister()
    case = sample_case()
    case["date_to"] = "1400-01-02"
    with pytest.raises(HistoricalCaseRegisterError):
        registry.register_case(case)


def test_rejects_party_with_unknown_case():
    registry = HistoricalCaseRegister()
    with pytest.raises(HistoricalCaseRegisterError):
        registry.add_party({
            "party_id": "P-1", "case_id": "MISSING", "party_role": "plaintiff",
            "source_ref": "fixture",
        })


def test_rights_basis_required_for_assessed_rights():
    registry = HistoricalCaseRegister()
    registry.register_case(sample_case())
    with pytest.raises(HistoricalCaseRegisterError):
        registry.add_evidence({
            "evidence_id": "E-1", "case_id": "CASE-TEST-1",
            "evidence_type": "original_document", "evidence_status": "image_seen",
            "repository": "Archive", "locator": "box 1", "rights_status": "permitted",
        })
