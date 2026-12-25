"""Tests for the fourth OMEGA Execution and Operations Center."""
import pytest

from worldcore.kernel import Kernel
from worldcore.omega import OmegaControlPlane
from worldcore.omega_execution_function_registry import OMEGA_EXECUTION_CENTER_ID


def test_execution_registry_has_100_linked_subfunctions(tmp_path):
    kernel = Kernel(tmp_path / "execution-registry.db")
    try:
        omega = OmegaControlPlane(kernel)
        catalog = omega.list_execution_functions()
        assert catalog["validation"]["valid"] is True
        assert len(catalog["subfunctions"]) == 100
        assert [item["sequence"] for item in catalog["subfunctions"]] == list(range(1, 101))
        assert all(item["parent_function_id"] == OMEGA_EXECUTION_CENTER_ID
                   for item in catalog["subfunctions"])
    finally:
        kernel.close()


def test_execution_center_is_connected_to_global_catalog(tmp_path):
    kernel = Kernel(tmp_path / "execution-global-catalog.db")
    try:
        omega = OmegaControlPlane(kernel)
        catalog = omega.list_functions()
        assert catalog["main_function_count"] == 8
        assert catalog["total_subfunction_count"] == 800
        assert catalog["all_links_valid"] is True
        validation = omega.validate_all_function_links()
        assert validation["valid"] is True
        assert validation["main_function_count"] == 8
        assert validation["total_subfunction_count"] == 800
    finally:
        kernel.close()


def test_execution_capabilities_report_real_routes_and_placeholders(tmp_path):
    kernel = Kernel(tmp_path / "execution-capabilities.db")
    try:
        omega = OmegaControlPlane(kernel)
        capabilities = omega.list_execution_function_capabilities()
        assert capabilities["total"] == 100
        assert capabilities["dispatch_routes"] == 100
        assert capabilities["implemented_stateful_routes"] == 7
        assert capabilities["record_only_placeholder_routes"] == 93
        assert capabilities["distinct_handler_kinds"] == 8
        assert capabilities["dispatch_enabled"] is False
        assert capabilities["execution_authorized"] is False
        assert capabilities["coverage"]["valid"] is True
        assert capabilities["coverage"]["missing_sequences"] == []
        assert capabilities["coverage"]["duplicate_sequences"] == []
    finally:
        kernel.close()


def test_execution_task_lifecycle_is_persistent_and_audited(tmp_path):
    database = tmp_path / "execution-tasks.db"
    kernel = Kernel(database)
    try:
        omega = OmegaControlPlane(kernel)
        created = omega.create_execution_task(
            "Prepare deployment", {"environment": "staging"}, actor="operator"
        )
        task_id = created["task_id"]
        assert created["state"] == "queued"
        assert omega.get_execution_task(task_id)["payload"]["environment"] == "staging"

        planned = omega.transition_execution_task(task_id, "planned", "operator", "Plan checked")
        assert planned["state"] == "planned"
        running = omega.transition_execution_task(task_id, "running", "dispatcher", "Explicit dispatch record")
        assert running["state"] == "running"
        completed = omega.transition_execution_task(task_id, "completed", "reviewer", "Result verified")
        assert completed["state"] == "completed"
        assert len(omega.execution_function_runtime.tasks.history(task_id)) == 4
        assert any(item["task_id"] == task_id for item in omega.list_execution_tasks())
        assert omega.audit_integrity()["ok"] is True
    finally:
        kernel.close()

    reopened = Kernel(database)
    try:
        omega = OmegaControlPlane(reopened)
        assert omega.get_execution_task(task_id)["state"] == "completed"
    finally:
        reopened.close()


def test_execution_task_rejects_invalid_transitions_and_unknown_tasks(tmp_path):
    kernel = Kernel(tmp_path / "execution-invalid.db")
    try:
        omega = OmegaControlPlane(kernel)
        with pytest.raises(ValueError):
            omega.create_execution_task("")
        task = omega.create_execution_task("Test task")
        with pytest.raises(ValueError, match="Invalid execution task transition"):
            omega.transition_execution_task(task["task_id"], "completed")
        with pytest.raises(KeyError, match="Execution task not found"):
            omega.transition_execution_task("missing-task", "planned")
        with pytest.raises(KeyError):
            omega.execute_execution_subfunction(f"{OMEGA_EXECUTION_CENTER_ID}.101")
    finally:
        kernel.close()


def test_execution_subfunction_entry_records_task_without_arbitrary_dispatch(tmp_path):
    kernel = Kernel(tmp_path / "execution-entry.db")
    try:
        omega = OmegaControlPlane(kernel)
        result = omega.execute_execution_subfunction(
            f"{OMEGA_EXECUTION_CENTER_ID}.001",
            {"title": "Collect service status", "payload": {"scope": "local"}},
        )
        assert result["status"] == "completed"
        assert result["executed"] is True
        assert result["execution_authorized"] is False
        assert result["result"]["task"]["state"] == "queued"
        capabilities = omega.list_execution_function_capabilities()
        assert capabilities["total"] == 100
        assert capabilities["dispatch_enabled"] is False
    finally:
        kernel.close()
