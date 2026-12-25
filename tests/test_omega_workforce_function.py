"""Regression and contract tests for OMEGA main function 007."""
import pytest

from worldcore.kernel import Kernel
from worldcore.omega import OmegaControlPlane
from worldcore.omega_workforce_function_registry import (
    OMEGA_WORKFORCE_CENTER_ID,
    OmegaWorkforceFunctionRegistry,
)


def test_workforce_registry_contains_exactly_100_ordered_unique_subfunctions():
    registry = OmegaWorkforceFunctionRegistry()
    items = registry.list_subfunctions()

    assert registry.validate()["valid"] is True
    assert len(items) == 100
    assert [item["sequence"] for item in items] == list(range(1, 101))
    assert len({item["function_id"] for item in items}) == 100
    assert items[0]["function_id"] == f"{OMEGA_WORKFORCE_CENTER_ID}.001"
    assert items[-1]["function_id"] == f"{OMEGA_WORKFORCE_CENTER_ID}.100"
    assert all(item["parent_function_id"] == OMEGA_WORKFORCE_CENTER_ID for item in items)
    assert all(item["kind"] == "subfunction" for item in items)


def test_workforce_registry_declares_all_six_upstream_dependencies():
    registry = OmegaWorkforceFunctionRegistry()
    dependencies = set(registry.parent["depends_on"])

    assert dependencies == {
        "pico.omega.central_brain",
        "omega.decision_center",
        "omega.governance_security_center",
        "omega.execution_operations_center",
        "omega.evidence_subfunction_control_center",
        "omega.intelligence_evolution_center",
    }


def test_control_plane_exposes_workforce_catalog_and_native_capability_report(tmp_path):
    omega = OmegaControlPlane(Kernel(tmp_path / "workforce-catalog.sqlite3"))

    catalog = omega.list_workforce_functions()

    assert catalog["parent"]["function_id"] == OMEGA_WORKFORCE_CENTER_ID
    assert catalog["validation"]["valid"] is True
    assert len(catalog["subfunctions"]) == 100
    assert catalog["capabilities"]["total"] == 100
    assert catalog["capabilities"]["implemented"] == 100
    assert catalog["capabilities"]["execution_mode"] == "native_read_only_workforce_inventory"
    assert catalog["capabilities"]["agent_task_dispatch_enabled"] is False
    assert catalog["capabilities"]["agent_creation_enabled"] is False
    assert catalog["capabilities"]["configuration_mutations_enabled"] is False


@pytest.mark.parametrize(
    ("sequence", "expected_section"),
    [
        (1, "capability_catalog"),
        (10, "capability_catalog"),
        (21, "task_inventory"),
        (30, "task_inventory"),
        (41, "team_management"),
        (50, "team_management"),
        (61, "authorization_review"),
        (70, "authorization_review"),
        (100, "capability_catalog"),
    ],
)
def test_workforce_subfunction_routes_to_its_read_only_handler(
    tmp_path, sequence, expected_section
):
    omega = OmegaControlPlane(Kernel(tmp_path / f"workforce-route-{sequence}.sqlite3"))
    function_id = f"{OMEGA_WORKFORCE_CENTER_ID}.{sequence:03d}"

    result = omega.execute_workforce_subfunction(function_id)

    assert result["status"] == "completed"
    assert result["executed"] is True
    assert result["function_id"] == function_id
    assert result["parent_function_id"] == OMEGA_WORKFORCE_CENTER_ID
    assert expected_section in result["result"]
    assert result["execution_authorized"] is False
    assert result["mutation_applied"] is False
    assert result["result"]["agent_task_dispatched"] is False
    assert result["result"]["agent_created"] is False
    assert result["result"]["configuration_changed"] is False



def test_all_100_workforce_subfunctions_have_executable_read_only_handlers(tmp_path):
    omega = OmegaControlPlane(Kernel(tmp_path / "workforce-all-handlers.sqlite3"))
    items = omega.workforce_function_registry.list_subfunctions()

    assert len(items) == 100
    for item in items:
        result = omega.execute_workforce_subfunction(item["function_id"])
        assert result["status"] == "completed"
        assert result["executed"] is True
        assert result["function_id"] == item["function_id"]
        assert result["mutation_applied"] is False
        assert result["execution_authorized"] is False

def test_workforce_task_inventory_reports_real_agent_fleet_without_dispatch(tmp_path):
    omega = OmegaControlPlane(Kernel(tmp_path / "workforce-inventory.sqlite3"))

    result = omega.execute_workforce_subfunction(
        f"{OMEGA_WORKFORCE_CENTER_ID}.021", {"limit": 10}
    )

    fleet = result["result"]["agent_fleet"]
    assert result["result"]["agent_count"] == 40
    assert result["result"]["task_count"] == 0
    assert len(fleet["agents"]) == 40
    assert result["result"]["task_inventory"] == []
    assert fleet["configured_handler_count"] == 0
    assert result["result"]["agent_task_dispatched"] is False


def test_workforce_execution_records_evidence_and_audit_event(tmp_path):
    kernel = Kernel(tmp_path / "workforce-evidence.sqlite3")
    omega = OmegaControlPlane(kernel)
    function_id = f"{OMEGA_WORKFORCE_CENTER_ID}.001"

    result = omega.execute_workforce_subfunction(function_id, {"actor": "test-suite"})

    assert result["status"] == "completed"
    activity = omega.evidence_function_runtime.list_activity(function_id)
    assert activity[0]["operation"] == "workforce_subfunction.request"
    assert activity[0]["outcome"] == "completed"
    events = kernel.list_events()
    assert any(
        item["name"] == "omega.workforce.subfunction.executed"
        and item["payload"]["function_id"] == function_id
        for item in events
    )


@pytest.mark.parametrize(
    ("function_id", "payload", "error", "message"),
    [
        (None, {}, TypeError, "function_id must be text"),
        ("omega.unknown.001", {}, KeyError, "Unknown OMEGA"),
        (f"{OMEGA_WORKFORCE_CENTER_ID}.001", [], ValueError, "payload must be an object"),
        (\n            f"{OMEGA_WORKFORCE_CENTER_ID}.001",\n            {"limit": True},\n            ValueError,\n            "limit must be an integer",\n        ),
        (f"{OMEGA_WORKFORCE_CENTER_ID}.001", {"limit": 0}, ValueError, "limit must be an integer"),
        (\n            f"{OMEGA_WORKFORCE_CENTER_ID}.001",\n            {"limit": 501},\n            ValueError,\n            "limit must be an integer",\n        ),
        (\n            f"{OMEGA_WORKFORCE_CENTER_ID}.001",\n            {f"field_{index}": index for index in range(33)},\n            ValueError,\n            "at most 32 fields",\n        ),
    ],
)
def test_workforce_runtime_rejects_invalid_requests(
    tmp_path, function_id, payload, error, message
):
    omega = OmegaControlPlane(Kernel(tmp_path / "workforce-invalid.sqlite3"))

    with pytest.raises(error, match=message):
        omega.execute_workforce_subfunction(function_id, payload)


def test_workforce_subfunction_list_is_defensive_copy():
    registry = OmegaWorkforceFunctionRegistry()
    items = registry.list_subfunctions()
    items[0]["name"] = "tampered"
    items[0]["status"] = "disabled"

    original = registry.get_subfunction(f"{OMEGA_WORKFORCE_CENTER_ID}.001")
    assert original["name"] != "tampered"
    assert original["status"] == "registered"


def test_workforce_runtime_does_not_change_fleet_or_grant_execution_authority(tmp_path):
    omega = OmegaControlPlane(Kernel(tmp_path / "workforce-no-mutation.sqlite3"))
    before = omega.agent_fleet.status()

    result = omega.execute_workforce_subfunction(
        f"{OMEGA_WORKFORCE_CENTER_ID}.100",
        {"actor": "security-test"},
    )

    after = omega.agent_fleet.status()
    assert after == before
    assert result["execution_authorized"] is False
    assert result["mutation_applied"] is False
    assert result["result"]["human_approval_required"] is True
    assert result["result"]["agent_task_dispatched"] is False
