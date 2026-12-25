import pytest
from fastapi.testclient import TestClient

from worldcore.ai.subfunction_registry import (
    SubfunctionDefinition,
    SubfunctionRegistry,
)
from worldcore.app import create_app


def catalogue():
    return [
        SubfunctionDefinition("ORC-001", "ORC-A", "Register model"),
        SubfunctionDefinition(
            "ORC-002", "ORC-A", "Validate model",
            dependencies=("ORC-001",), required_permissions=("ai.models.validate",),
        ),
    ]


def test_catalogue_registration_is_idempotent_and_preserves_status(tmp_path):
    registry = SubfunctionRegistry(tmp_path / "registry.db")
    assert registry.register_catalogue(catalogue()) == 2
    registry.set_status(
        "ORC-001", "implemented", actor_id="operator",
        implementation_ref="worldcore/ai/model_registry.py",
    )
    registry.register_catalogue(catalogue())
    assert registry.get("ORC-001")["status"] == "implemented"
    assert registry.summary()["total"] == 2


def test_catalogue_rejects_duplicate_ids_and_unknown_dependencies(tmp_path):
    registry = SubfunctionRegistry(tmp_path / "registry.db")
    with pytest.raises(ValueError, match="Duplicate"):
        registry.register_catalogue([
            SubfunctionDefinition("ORC-001", "ORC-A", "First"),
            SubfunctionDefinition("ORC-001", "ORC-A", "Duplicate"),
        ])
    with pytest.raises(ValueError, match="Unknown dependencies"):
        registry.register_catalogue([
            SubfunctionDefinition("ORC-002", "ORC-A", "Second", dependencies=("MISSING",)),
        ])


def test_verified_requires_implementation_test_and_verified_dependencies(tmp_path):
    registry = SubfunctionRegistry(tmp_path / "registry.db")
    registry.register_catalogue(catalogue())
    with pytest.raises(ValueError, match="Implementation reference"):
        registry.set_status("ORC-001", "implemented", actor_id="operator")
    registry.set_status(
        "ORC-001", "implemented", actor_id="operator",
        implementation_ref="worldcore/ai/model_registry.py",
    )
    registry.set_status(
        "ORC-001", "verified", actor_id="operator",
        implementation_ref="worldcore/ai/model_registry.py",
        test_ref="tests/test_model_registry.py",
    )
    with pytest.raises(ValueError, match="dependencies must be verified"):
        registry.set_status(
            "ORC-002", "verified", actor_id="operator",
            implementation_ref="worldcore/ai/model_registry.py",
            test_ref="tests/test_model_registry.py",
        )


def test_status_change_is_audited_and_invalid_status_is_rejected(tmp_path):
    registry = SubfunctionRegistry(tmp_path / "registry.db")
    registry.register_catalogue(catalogue())
    with pytest.raises(ValueError, match="Unknown"):
        registry.set_status("ORC-001", "done", actor_id="operator")
    registry.set_status("ORC-001", "in_progress", actor_id="operator")
    events = registry.audit("ORC-001")
    assert events[0]["action"] == "status:in_progress"
    assert events[0]["actor_id"] == "operator"


def test_api_exposes_read_only_registry_summary_and_catalogue(tmp_path):
    client = TestClient(create_app(database_path=tmp_path / "api.db"))
    summary = client.get("/ai/orchestrator/subfunctions/summary")
    assert summary.status_code == 200
    assert summary.json()["total"] == 0
    assert client.get("/ai/orchestrator/subfunctions/UNKNOWN").status_code == 404
