"""Tests for AI Orchestrator functions 005–008 batch integration."""
import pytest
from worldcore.ai_orchestrator_batch_registry import AIOrchestratorBatchRegistry
from worldcore.ai_orchestrator_batch_runtime import AIOrchestratorBatchRuntime


def test_four_catalogs_have_two_thousand_stable_subfunctions():
    registry = AIOrchestratorBatchRegistry()
    result = registry.validate()
    assert result["valid"] is True
    assert result["subfunction_count"] == 2000
    assert result["per_function"] == {
        "ai_orchestrator.005": 500, "ai_orchestrator.006": 500,
        "ai_orchestrator.007": 500, "ai_orchestrator.008": 500,
    }
    assert len({x["function_id"] for x in registry.list_subfunctions()}) == 2000


def test_all_four_functions_have_25_domain_dispatchers():
    runtime = AIOrchestratorBatchRuntime(":memory:")
    try:
        assert len(runtime._handlers) == 4
        assert all(len(handlers) == 25 for handlers in runtime._handlers.values())
        for item in runtime.registry.list_subfunctions():
            result = runtime.execute(item["function_id"], {"data": {"probe": True}})
            assert result["executed"] is True
            assert result["external_dispatch"] is False
    finally:
        runtime.close()


def test_records_are_tenant_and_function_scoped():
    runtime = AIOrchestratorBatchRuntime(":memory:")
    try:
        created = runtime.execute(
            "ai_orchestrator.007.002", {"data": {"note": "alpha"}}, "tenant-a"
        )
        record_id = created["result"]["record_id"]
        found = runtime.execute("ai_orchestrator.007.003", {"record_id": record_id}, "tenant-a")
        assert found["result"]["record"]["payload"]["note"] == "alpha"
        with pytest.raises(KeyError):
            runtime.execute("ai_orchestrator.007.003", {"record_id": record_id}, "tenant-b")
        with pytest.raises(KeyError):
            runtime.execute("ai_orchestrator.006.003", {"record_id": record_id}, "tenant-a")
    finally:
        runtime.close()


def test_tool_execution_never_dispatches_and_requires_approval():
    runtime = AIOrchestratorBatchRuntime(":memory:")
    try:
        result = runtime.execute("ai_orchestrator.008.016", {}, "tenant-a")
        assert result["result"]["authorized"] is False
        assert result["external_dispatch"] is False
        simulated = runtime.execute("ai_orchestrator.008.013", {}, "tenant-a")
        assert simulated["result"]["executed"] is False
    finally:
        runtime.close()


def test_payload_and_tenant_validation():
    runtime = AIOrchestratorBatchRuntime(":memory:")
    try:
        with pytest.raises(ValueError):
            runtime.execute("ai_orchestrator.005.001", {"bad": object()})
        with pytest.raises(ValueError):
            runtime.execute("ai_orchestrator.005.001", {}, "")
        with pytest.raises(KeyError):
            runtime.execute("ai_orchestrator.009.001", {})
    finally:
        runtime.close()


def test_omega_control_plane_exposes_batch_catalog_and_execution(tmp_path):
    from worldcore.kernel import Kernel
    from worldcore.omega import OmegaControlPlane

    kernel = Kernel(tmp_path / "ai-orchestrator-batch.db")
    omega = OmegaControlPlane(kernel)
    try:
        catalog = omega.list_ai_orchestrator_batch_functions()
        assert catalog["validation"]["valid"] is True
        assert len(catalog["subfunctions"]) == 2000
        result = omega.execute_ai_orchestrator_batch_subfunction(
            "ai_orchestrator.005.002", {"data": {"title": "Plan item"}},
            tenant_id="tenant-one",
        )
        assert result["result"]["record_id"]
        assert result["external_dispatch"] is False
    finally:
        omega.ai_orchestrator_batch_runtime.close()
        omega.execution_function_runtime.tasks.close()
        kernel.close()


def test_central_ai_orchestrator_lists_and_routes_all_2000_batch_subfunctions(tmp_path):
    from worldcore.ai.central_coordination import CentralCoordinationRuntime
    from worldcore.ai.orchestrator import AIOrchestrator
    from worldcore.database import TaskStore
    from worldcore.kernel import Kernel
    from worldcore.omega import OmegaControlPlane

    database_path = tmp_path / "central-batch.db"
    kernel = Kernel(database_path)
    omega = OmegaControlPlane(kernel)
    task_store = TaskStore(database_path)
    central = CentralCoordinationRuntime(
        orchestrator=AIOrchestrator(),
        task_store=task_store,
        omega_control_plane=omega,
    )
    try:
        listed = central.list_batch_subfunctions()
        assert len(listed) == 2000
        assert all(item["handler_registered"] for item in listed)
        assert all(item["execution_available"] for item in listed)
        assert len(central.list_all_subfunctions()) == 2500

        for parent_id in (
            "ai_orchestrator.005",
            "ai_orchestrator.006",
            "ai_orchestrator.007",
            "ai_orchestrator.008",
        ):
            inspected = central.execute(
                f"{parent_id}.001", action="inspect",
                payload={"tenant_id": "central-integration"},
            )
            assert inspected["parent_function_id"] == parent_id
            created = central.execute(
                f"{parent_id}.002", action="run",
                payload={"tenant_id": "central-integration", "data": {"probe": parent_id}},
            )
            assert created["result"]["record_id"]
            assert created["external_dispatch"] is False
    finally:
        omega.ai_orchestrator_batch_runtime.close()
        omega.execution_function_runtime.tasks.close()
        kernel.close()
