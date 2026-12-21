from __future__ import annotations

import json
from pathlib import Path

import pytest

from worldcore.contracts.loader import ContractBundle, ContractBundleError, strict_json_load
from worldcore.contracts.schema_validator import validate_contract


ROOT = Path(__file__).resolve().parents[2]
BUNDLE_DIR = ROOT / "schemas" / "propulsive_core_1"


def test_registry_loads_and_all_contract_schemas_pass_meta_schema():
    import jsonschema

    bundle = ContractBundle(BUNDLE_DIR)
    assert len(bundle.entries) == 11
    for contract_id in bundle.entries:
        schema = bundle.schema_for(contract_id)
        jsonschema.Draft202012Validator.check_schema(schema)


def test_unknown_contract_fails_closed():
    bundle = ContractBundle(BUNDLE_DIR)
    with pytest.raises(ContractBundleError, match="unknown contract_id"):
        bundle.schema_for("not_registered")


def test_required_fields_are_enforced():
    bundle = ContractBundle(BUNDLE_DIR)
    report = validate_contract(bundle, "global_request_envelope", {})
    assert report["valid"] is False
    assert report["status"] == "FAIL"
    assert report["release_authorized"] is False
    assert report["findings"]


def test_unknown_fields_are_rejected():
    bundle = ContractBundle(BUNDLE_DIR)
    report = validate_contract(
        bundle,
        "global_request_envelope",
        {"schema_version": "1.0.0", "unexpected": True},
    )
    assert report["valid"] is False
    assert any(item["keyword"] == "additionalProperties" for item in report["findings"])


def test_duplicate_json_keys_are_rejected(tmp_path):
    path = tmp_path / "duplicate.json"
    path.write_text('{"a": 1, "a": 2}', encoding="utf-8")
    with pytest.raises(ContractBundleError, match="duplicate JSON object key"):
        strict_json_load(path)


def test_non_finite_json_numbers_are_rejected(tmp_path):
    path = tmp_path / "nan.json"
    path.write_text('{"value": NaN}', encoding="utf-8")
    with pytest.raises(ContractBundleError, match="non-finite JSON number"):
        strict_json_load(path)


def test_bundle_digest_is_stable_for_same_tree():
    first = ContractBundle(BUNDLE_DIR)
    second = ContractBundle(BUNDLE_DIR)
    assert first.bundle_sha256 == second.bundle_sha256
    assert len(first.bundle_sha256) == 64


def test_registry_json_is_strictly_parseable():
    registry = json.loads((BUNDLE_DIR / "registry.json").read_text(encoding="utf-8"))
    assert registry["status"] == "bootstrap"
    assert all(item["status"] == "proposed" for item in registry["contracts"])
