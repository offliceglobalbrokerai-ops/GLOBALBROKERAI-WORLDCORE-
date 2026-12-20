import copy
import json
from pathlib import Path

import pytest

from worldcore.court_registry_validator import (
    CourtRegistryValidationError,
    SCHEMA_PATH,
    load_and_validate_registry,
    validate_registry,
    validate_registry_or_raise,
)

ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = ROOT / "data" / "justice" / "cz_court_identity_registry_v1.json"


def sample():
    return json.loads(DATA_PATH.read_text(encoding="utf-8"))


def test_schema_and_current_partial_registry_validate():
    assert SCHEMA_PATH.is_file()
    registry = load_and_validate_registry()
    assert registry["registry_status"] == "partial_inventory"
    assert validate_registry(registry) == []


def test_duplicate_ids_are_rejected():
    registry = sample()
    registry["records"].append(copy.deepcopy(registry["records"][0]))
    assert any(item.startswith("duplicate_court_id:") for item in validate_registry(registry))


def test_verified_identity_requires_verified_source():
    registry = sample()
    registry["records"][0]["identity_status"] = "verified"
    assert any(item.startswith("verified_identity_without_verified_source:") for item in validate_registry(registry))


def test_unsupported_relationship_edges_are_blocked_in_v1():
    registry = sample()
    registry["records"][0]["successor_court_ids"] = ["CZ-COURT-EXAMPLE"]
    assert any(item.startswith("relationship_edges_require_evidence_schema_v2:") for item in validate_registry(registry))


def test_reversed_validity_interval_is_rejected():
    registry = sample()
    registry["records"][0]["valid_from"] = "2020-01-02"
    registry["records"][0]["valid_to"] = "2020-01-01"
    assert any(item.startswith("invalid_validity_interval:") for item in validate_registry(registry))


def test_raise_api_rejects_invalid_registry():
    registry = sample()
    registry["records"][0]["court_id"] = "bad-id"
    with pytest.raises(CourtRegistryValidationError):
        validate_registry_or_raise(registry)
