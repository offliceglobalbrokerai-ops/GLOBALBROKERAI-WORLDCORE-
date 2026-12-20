import json
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = ROOT / "schemas" / "cz_court_inventory_scope_v1.schema.json"
DATA = ROOT / "data" / "justice" / "cz_court_inventory_scope_v1.json"


def load():
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    data = json.loads(DATA.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return schema, data


def test_scope_baseline_schema_validates():
    schema, data = load()
    errors = list(Draft202012Validator(schema, format_checker=FormatChecker()).iter_errors(data))
    assert errors == []


def test_first_instance_scope_count_is_86():
    _, data = load()
    assert data["derived_counts"]["first_instance_units_including_prague_and_brno"] == 86
    assert sum(x["scope_count"] for x in data["court_levels"] if x["level_id"] in {
        "district_equivalent_first_instance", "municipal_court_brno", "prague_district_courts"
    }) == 86


def test_missing_evidence_statement_is_rejected():
    schema, data = load()
    del data["court_levels"][0]["evidence"]["statement"]
    errors = list(Draft202012Validator(schema, format_checker=FormatChecker()).iter_errors(data))
    assert errors


def test_negative_scope_count_is_rejected():
    schema, data = load()
    data["court_levels"][0]["scope_count"] = -1
    errors = list(Draft202012Validator(schema, format_checker=FormatChecker()).iter_errors(data))
    assert errors


def test_status_does_not_claim_named_inventory_complete():
    _, data = load()
    assert data["status"] == "source_supported_scope_not_individual_court_inventory"
    assert any("not a complete list of named institutions" in item for item in data["limitations"])
