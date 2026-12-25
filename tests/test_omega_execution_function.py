"""Pre-test coverage for the 500-entry OMEGA Execution & Automation Center."""
import pytest
from worldcore.kernel import Kernel
from worldcore.omega import OmegaControlPlane
from worldcore.omega_execution_function_registry import OMEGA_EXECUTION_CENTER_ID

def test_execution_registry_has_500_subfunctions_in_25_groups(tmp_path):
    kernel = Kernel(tmp_path / "execution-registry.db")
    try:
        omega = OmegaControlPlane(kernel); catalog = omega.list_execution_functions()
        assert catalog["validation"]["valid"] is True
        assert len(catalog["subfunctions"]) == 500
        assert [item["sequence"] for item in catalog["subfunctions"]] == list(range(1, 501))
        assert all(item["parent_function_id"] == OMEGA_EXECUTION_CENTER_ID for item in catalog["subfunctions"])
        assert [len(omega.execution_function_registry.list_subfunctions(i)) for i in range(1, 26)] == [20] * 25
    finally: kernel.close()

def test_execution_center_is_connected_to_global_catalog(tmp_path):
    kernel = Kernel(tmp_path / "execution-global-catalog.db")
    try:
        omega = OmegaControlPlane(kernel); catalog = omega.list_functions()
        assert catalog["main_function_count"] == 5
        assert catalog["total_subfunction_count"] == 1300
        assert catalog["all_links_valid"] is True
        validation = omega.validate_all_function_links()
        assert validation["valid"] is True and validation["total_subfunction_count"] == 1300
    finally: kernel.close()

def test_execution_task_lifecycle_is_persistent_and_audited(tmp_path):
    database = tmp_path / "execution-tasks.db"; kernel = Kernel(database)
    try:
        omega = OmegaControlPlane(kernel)
        created = omega.create_execution_task("Prepare deployment", {"environment": "staging"}, actor="operator")
        task_id = created["task_id"]
        assert created["state"] == "queued"
        assert omega.get_execution_task(task_id)["payload"]["environment"] == "staging"
        assert omega.transition_execution_task(task_id, "planned", "operator", "Plan checked")["state"] == "planned"
        assert omega.transition_execution_task(task_id, "running", "dispatcher", "Explicit dispatch record")["state"] == "running"
        assert omega.transition_execution_task(task_id, "completed", "reviewer", "Result verified")["state"] == "completed"
        assert len(omega.execution_function_runtime.tasks.history(task_id)) == 4
        assert any(item["task_id"] == task_id for item in omega.list_execution_tasks())
        assert omega.audit_integrity()["ok"] is True
    finally: kernel.close()
    reopened = Kernel(database)
    try:
        omega = OmegaControlPlane(reopened); assert omega.get_execution_task(task_id)["state"] == "completed"
    finally: reopened.close()

def test_execution_task_rejects_invalid_transitions_and_unknown_tasks(tmp_path):
    kernel = Kernel(tmp_path / "execution-invalid.db")
    try:
        omega = OmegaControlPlane(kernel)
        with pytest.raises(ValueError): omega.create_execution_task("")
        task = omega.create_execution_task("Test task")
        with pytest.raises(ValueError, match="Invalid execution task transition"):
            omega.transition_execution_task(task["task_id"], "completed")
        with pytest.raises(KeyError, match="Execution task not found"):
            omega.transition_execution_task("missing-task", "planned")
        with pytest.raises(KeyError): omega.execute_execution_subfunction(f"{OMEGA_EXECUTION_CENTER_ID}.501")
    finally: kernel.close()

def test_every_subfunction_has_a_bound_domain_handler(tmp_path):
    kernel = Kernel(tmp_path / "execution-all-handlers.db")
    try:
        omega = OmegaControlPlane(kernel); runtime = omega.execution_function_runtime
        assert len(runtime._domain_handlers) == 25
        for item in omega.execution_function_registry.list_subfunctions():
            result = omega.execute_execution_subfunction(item["function_id"], {"action": "preflight"})
            assert result["status"] == "prepared"
            assert result["execution_authorized"] is False and result["dispatch_enabled"] is False
            assert result["result"]["group_number"] == item["group_number"]
    finally: kernel.close()

def test_first_subfunction_registers_task_but_does_not_dispatch(tmp_path):
    kernel = Kernel(tmp_path / "execution-entry.db")
    try:
        omega = OmegaControlPlane(kernel)
        result = omega.execute_execution_subfunction(f"{OMEGA_EXECUTION_CENTER_ID}.001",
            {"title": "Collect service status", "payload": {"scope": "local"}})
        assert result["status"] == "prepared" and result["executed"] is True
        assert result["execution_authorized"] is False
        assert result["result"]["task"]["state"] == "queued"
        assert omega.list_execution_function_capabilities()["total"] == 500
    finally: kernel.close()
