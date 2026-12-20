import json
from pathlib import Path


REGISTRY = (
    Path(__file__).resolve().parents[1]
    / "data"
    / "justice"
    / "cz_court_source_registry_v1.json"
)


def test_registry_is_valid_json_and_has_four_isolated_sources():
    data = json.loads(REGISTRY.read_text(encoding="utf-8"))
    assert data["schema_version"] == "1.0.0"
    assert data["jurisdiction_id"] == "CZ"
    ids = [item["source_id"] for item in data["sources"]]
    assert ids == ["CZ-MSP-JUSTICE", "CZ-NS", "CZ-NSS", "CZ-US-NALUS"]
    assert len(ids) == len(set(ids))


def test_unverified_ministry_identifier_is_not_canonicalized():
    data = json.loads(REGISTRY.read_text(encoding="utf-8"))
    source = next(item for item in data["sources"] if item["source_id"] == "CZ-MSP-JUSTICE")
    identifier = source["identifier_fields"][0]
    assert identifier["source_field"] == "jednaciCislo"
    assert identifier["classification_status"] == "unverified"


def test_registry_does_not_authorize_bulk_harvesting_or_claim_imports():
    data = json.loads(REGISTRY.read_text(encoding="utf-8"))
    assert data["rules"]["bulk_harvesting_allowed"] is False
    assert all(item["bulk_harvesting_allowed"] is False for item in data["sources"])
    assert data["metrics"]["records_imported"] == 0
    assert data["metrics"]["exact_file_numbers_extracted"] == 0


def test_source_specific_identifiers_remain_separate():
    data = json.loads(REGISTRY.read_text(encoding="utf-8"))
    nss = next(item for item in data["sources"] if item["source_id"] == "CZ-NSS")
    assert [item["source_field"] for item in nss["identifier_fields"]] == [
        "spisová značka", "sbírkové číslo"
    ]
    nalus = next(item for item in data["sources"] if item["source_id"] == "CZ-US-NALUS")
    assert [item["source_field"] for item in nalus["identifier_fields"]] == ["ECLI", "citation"]
