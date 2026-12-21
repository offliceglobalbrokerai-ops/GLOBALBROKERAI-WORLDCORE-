from __future__ import annotations

import json
from pathlib import Path

import jsonschema
import pytest

from worldcore.contracts.loader import ContractBundle, ContractBundleError, strict_json_load
from worldcore.contracts.schema_validator import validate_contract


ROOT = Path(__file__).resolve().parents[2]
BUNDLE_DIR = ROOT / "schemas" / "propulsive_core_1"
NOW = "2026-12-21T12:00:00Z"
ID = "object-000001"
HASH = "a" * 64
ACTOR = {"actor_id": "actor-0001", "actor_type": "human"}


def minimal_instances():
    return {
        "global_request_envelope": {
            "schema_version": "1.0.0", "request_id": "request-0001",
            "operation": "task.create", "submitted_at": NOW, "actor": ACTOR,
            "tenant_id": "tenant-001", "workspace_id": "workspace-01",
            "locale": "cs-CZ", "jurisdiction": "CZ",
            "data_classification": "internal",
            "input": {"input_type": "text", "text": "test"},
        },
        "task_execution_contract": {
            "schema_version": "1.0.0", "task_id": "task-000001",
            "request_id": "request-0001", "execution_id": "exec-000001",
            "state": "accepted", "state_version": 1, "goal": "test task",
            "created_at": NOW, "tenant_id": "tenant-001",
            "workspace_id": "workspace-01", "actor": ACTOR,
        },
        "context_reference_contract": {
            "schema_version": "1.0.0", "context_ref_id": "ctx-ref-001",
            "object_id": "object-000001", "object_version": "1.0.0",
            "content_hash": HASH, "tenant_id": "tenant-001",
            "workspace_id": "workspace-01", "owner_id": "owner-0001",
            "context_type": "document", "classification": "internal",
            "trust_status": "untrusted", "verification_status": "not_verified",
            "purpose_of_use": "task_context", "created_at": NOW,
        },
        "workflow_run_contract": {
            "schema_version": "1.0.0", "workflow_id": "workflow-001",
            "workflow_version": "1.0.0", "graph_hash": HASH,
            "run_id": "run-000001", "run_state": "created",
            "tenant_id": "tenant-001", "workspace_id": "workspace-01",
            "created_at": NOW,
            "nodes": [{"node_id": "node-0001", "node_type": "start",
                       "node_version": "1.0.0", "state": "pending"}],
        },
        "model_invocation_contract": {
            "schema_version": "1.0.0", "invocation_id": "invoke-001",
            "task_id": "task-000001", "route_decision_id": "route-0001",
            "provider_id": "provider-01", "model_id": "model-0001",
            "model_version": "1.0", "input_hash": HASH,
            "tenant_id": "tenant-001", "workspace_id": "workspace-01",
            "created_at": NOW, "privacy_mode": "local_only",
        },
        "tool_action_contract": {
            "schema_version": "1.0.0", "action_id": "action-0001",
            "connector_id": "connector-01", "connector_version": "1.0.0",
            "capability_id": "capability-01", "operation": "read",
            "tenant_id": "tenant-001", "workspace_id": "workspace-01",
            "actor": ACTOR, "authorization_decision_ref": "decision-01",
            "idempotency_key": "idempotency-0001", "side_effect_class": "read_only",
            "input_hash": HASH, "created_at": NOW,
        },
        "validation_attestation_contract": {
            "schema_version": "1.0.0", "validation_request_id": "val-req-001",
            "validation_run_id": "val-run-001", "subject_id": "subject-01",
            "subject_hash": HASH, "intended_use": "internal_preview",
            "profile_id": "profile-01", "profile_version": "1.0.0",
            "ruleset_version": "1.0.0", "validator_manifest_hash": HASH,
            "decision": "NOT_VERIFIED", "issued_at": NOW,
        },
        "event_envelope": {
            "schema_version": "1.0.0", "event_id": "event-0001",
            "event_type": "task.accepted", "event_version": 1,
            "producer_module": "A1", "aggregate_type": "task",
            "aggregate_id": "task-000001", "aggregate_version": 1,
            "tenant_id": "tenant-001", "workspace_id": "workspace-01",
            "occurred_at": NOW, "published_at": NOW,
            "classification": "internal", "payload_schema_ref": "task.accepted.v1",
        },
        "resource_budget_contract": {
            "schema_version": "1.0.0", "resource_request_id": "resource-001",
            "tenant_id": "tenant-001", "workspace_id": "workspace-01",
            "task_id": "task-000001", "resource_class": "cpu",
            "requested_capacity": 1, "budget_limit": 10, "unit": "cpu_seconds",
            "created_at": NOW, "decision": "RESERVED",
        },
        "policy_decision_contract": {
            "schema_version": "1.0.0", "decision_id": "decision-0001",
            "policy_id": "policy-0001", "policy_version": "1.0.0",
            "actor": ACTOR, "tenant_id": "tenant-001",
            "workspace_id": "workspace-01", "requested_action": "task.create",
            "decision": "DEFER", "evaluated_at": NOW, "evaluator_version": "1.0.0",
        },
        "error_recovery_contract": {
            "schema_version": "1.0.0", "error_id": "error-0001",
            "error_code": "request.schema_invalid", "category": "validation",
            "severity": "warning", "originating_module": "A1",
            "operation": "task.create", "retryability": "never",
            "occurred_at": NOW, "terminal_state": "open",
        },
    }


def test_registry_loads_and_all_contract_schemas_pass_meta_schema():
    bundle = ContractBundle(BUNDLE_DIR)
    assert len(bundle.entries) == 11
    jsonschema.Draft202012Validator.check_schema(bundle.common_schema)
    registry_schema = json.loads((BUNDLE_DIR / "registry.schema.json").read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator.check_schema(registry_schema)
    manifest = json.loads((BUNDLE_DIR / "registry.json").read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator(registry_schema).validate(manifest)
    for contract_id in bundle.entries:
        jsonschema.Draft202012Validator.check_schema(bundle.schema_for(contract_id))


def test_all_eleven_minimal_instances_validate_and_resolve_local_refs():
    bundle = ContractBundle(BUNDLE_DIR)
    instances = minimal_instances()
    assert set(instances) == set(bundle.entries)
    for contract_id, instance in instances.items():
        report = validate_contract(bundle, contract_id, instance)
        assert report["valid"] is True, (contract_id, report["findings"])
        assert report["authorization_verified"] is False
        assert report["semantic_validation_performed"] is False
        assert report["release_authorized"] is False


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
        bundle, "global_request_envelope",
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


def test_registry_manifest_matches_schema_files():
    bundle = ContractBundle(BUNDLE_DIR)
    for contract_id, entry in bundle.entries.items():
        assert entry["status"] == "proposed"
        assert entry["version"] == "1.0.0"
        assert bundle.schema_for(contract_id)["$schema"].endswith("/2020-12/schema")


def test_format_checker_rejects_invalid_timestamp():
    bundle = ContractBundle(BUNDLE_DIR)
    instance = minimal_instances()["global_request_envelope"]
    instance["submitted_at"] = "not-a-date"
    report = validate_contract(bundle, "global_request_envelope", instance)
    assert report["valid"] is False
    assert any(item["keyword"] == "format" for item in report["findings"])
