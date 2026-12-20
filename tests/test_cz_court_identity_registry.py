import json
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker


ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = ROOT / "schemas" / "cz_court_identity_registry_v1.schema.json"
DATA_PATH = ROOT / "data" / "justice" / "cz_court_identity_registry_v1.json"


def load():
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return schema, data


def test_court_identity_registry_matches_schema():
    schema, data = load()
    errors = list(Draft202012Validator(schema, format_checker=FormatChecker()).iter_errors(data))
    assert errors == []


def test_registry_is_explicitly_partial_and_records_are_provisional():
    _, data = load()
    assert data["registry_status"] == "partial_inventory"
    assert data["records"]
    assert all(row["identity_status"] == "provisional" for row in data["records"])


def test_no_historical_dates_or_relationships_are_invented():
    _, data = load()
    assert all(row["valid_from"] is None and row["valid_to"] is None for row in data["records"])
    assert all(not row["predecessor_court_ids"] and not row["successor_court_ids"]
               for row in data["records"])


def test_duplicate_court_ids_are_rejected_by_registry_test():
    _, data = load()
    ids = [row["court_id"] for row in data["records"]]
    assert len(ids) == len(set(ids))
