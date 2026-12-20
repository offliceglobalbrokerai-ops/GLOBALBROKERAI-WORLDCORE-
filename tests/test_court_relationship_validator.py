import copy
import json
from pathlib import Path

from worldcore.court_relationship_validator import (
    SCHEMA_PATH, load_and_validate_relationships, validate_relationships,
)

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "justice" / "cz_court_relationships_v2.json"
COURTS = ROOT / "data" / "justice" / "cz_court_identity_registry_v1.json"


def load():
    return json.loads(DATA.read_text(encoding="utf-8")), json.loads(COURTS.read_text(encoding="utf-8"))


def edge(courts):
    a, b = courts["records"][0]["court_id"], courts["records"][1]["court_id"]
    return {
        "relationship_id":"CZ-REL-TEST-001",
        "predecessor_court_id":a,"successor_court_id":b,
        "relationship_type":"legal_successor",
        "valid_from":"2000-01-01","valid_to":None,
        "legal_basis":{
            "act_title":"Synthetic test statute","citation":"§ 1",
            "effective_date":"2000-01-01","source_uri":"https://example.org/law",
            "source_sha256":"a"*64,"verification_status":"verified"
        },"evidence_status":"verified"
    }


def test_empty_live_registry_is_valid_and_schema_exists():
    assert SCHEMA_PATH.is_file()
    assert load_and_validate_relationships()["relationships"] == []


def test_evidence_backed_synthetic_edge_is_valid():
    payload, courts = load()
    payload["relationships"] = [edge(courts)]
    assert validate_relationships(payload, courts) == []


def test_unknown_successor_is_rejected():
    payload, courts = load()
    item = edge(courts)
    item["successor_court_id"] = "CZ-COURT-NOT-REGISTERED"
    payload["relationships"] = [item]
    assert any("unknown_successor_court_id" in e for e in validate_relationships(payload, courts))


def test_self_reference_is_rejected():
    payload, courts = load()
    item = edge(courts)
    item["successor_court_id"] = item["predecessor_court_id"]
    payload["relationships"] = [item]
    assert any("self_referential_relationship" in e for e in validate_relationships(payload, courts))


def test_verified_edge_requires_verified_legal_basis():
    payload, courts = load()
    item = edge(courts)
    item["legal_basis"]["verification_status"] = "reviewed"
    payload["relationships"] = [item]
    assert any("verified_edge_without_verified_legal_basis" in e for e in validate_relationships(payload, courts))


def test_reversed_dates_and_bad_hash_are_rejected():
    payload, courts = load()
    item = edge(courts)
    item["valid_from"], item["valid_to"] = "2021-01-01", "2020-01-01"
    item["legal_basis"]["source_sha256"] = "not-a-hash"
    payload["relationships"] = [item]
    errors = validate_relationships(payload, courts)
    assert any("invalid_relationship_interval" in e for e in errors)
    assert any("schema:" in e for e in errors)


def test_duplicate_relationship_ids_are_rejected():
    payload, courts = load()
    item = edge(courts)
    payload["relationships"] = [item, copy.deepcopy(item)]
    assert any("duplicate_relationship_id" in e for e in validate_relationships(payload, courts))
