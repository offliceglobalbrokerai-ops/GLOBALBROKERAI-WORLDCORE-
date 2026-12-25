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
    entries = registry.list_subfunctions()
    assert len({x["function_id"] for x in entries}) == 2000
    assert len({x["operation_key"] for x in entries}) == 2000
    assert all(x["description"] and x["handler_key"] for x in entries)


def test_all_four_functions_have_100_distinct_domain_handlers():
    runtime = AIOrchestratorBatchRuntime(":memory:")
    try:
        assert len(runtime._handlers) == 4
        assert all(len(handlers) == 25 for handlers in runtime._handlers.values())
        handlers = [
            handler for domains in runtime._handlers.values()
            for handler in domains.values()
        ]
        assert len({id(handler) for handler in handlers}) == 100

        for parent_id in runtime._handlers:
            for group in range(1, 26):
                sequence = (group - 1) * 20 + 1
                function_id = f"{parent_id}.{sequence:03d}"
                if parent_id.endswith(".005"):
                    payload = {"title": "Pre-test schedule"}
                    if group == 4:
                        payload = {"start_at": "2026-12-25T10:00:00+01:00",
                                   "end_at": "2026-12-25T11:00:00+01:00"}
                    elif group == 5:
                        payload = {"dependencies": []}
                    elif group in (6, 7, 13):
                        payload = {"resource_id": "resource-pretest"}
                    elif group in (8, 16):
                        payload = {"schedule": "0 9 * * 1"}
                    elif group in (9, 19):
                        payload = {"due_at": "2026-12-26T10:00:00+01:00"}
                elif parent_id.endswith(".006"):
                    payload = {"plugin_id": f"plugin-{group}", "version": "1.0.0",
                               "capabilities": ["pretest"]}
                elif parent_id.endswith(".007"):
                    payload = {"content": f"Memory domain {group}"}
                    if group == 16:
                        payload["source"] = "pretest"
                    if group == 17:
                        payload["confidence"] = 0.9
                else:
                    payload = {"tool_id": f"tool-{group}",
                               "input_schema": {"type": "object", "properties": {}}}
                result = runtime.execute(function_id, payload, "pretest-tenant")
                assert result["status"] == "validated"
                assert result["external_dispatch"] is False
    finally:
        runtime.close()


def test_records_are_tenant_and_function_scoped():
    runtime = AIOrchestratorBatchRuntime(":memory:")
    try:
        missing = runtime.execute("ai_orchestrator.005.003", {}, "tenant-a")
        assert missing["status"] == "needs_input"
        assert missing["executed"] is False
        created = runtime.execute(
            "ai_orchestrator.007.002",
            {"content": "alpha note", "data": {"note": "alpha"}}, "tenant-a"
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
            runtime.execute("ai_orchestrator.005.001", {"bad": object()}, "tenant-a")
        with pytest.raises(ValueError):
            runtime.execute("ai_orchestrator.005.001", {}, "")
        with pytest.raises(KeyError):
            runtime.execute("ai_orchestrator.009.001", {}, "tenant-a")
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
            create_payload = {"tenant_id": "central-integration"}
            if parent_id.endswith(".005"):
                create_payload["data"] = {"title": "Central schedule"}
            elif parent_id.endswith(".006"):
                create_payload.update({
                    "plugin_id": "central-plugin", "version": "1.0.0",
                    "capabilities": ["pretest"],
                    "data": {"description": "Central plugin"},
                })
            elif parent_id.endswith(".007"):
                create_payload.update({
                    "content": "Central memory", "data": {"kind": "pretest"},
                })
            else:
                create_payload.update({
                    "tool_id": "central-tool",
                    "input_schema": {"type": "object", "properties": {}},
                    "data": {"description": "Central tool"},
                })
            created = central.execute(
                f"{parent_id}.002", action="run", payload=create_payload,
            )
            assert created["result"]["record_id"]
            assert created["external_dispatch"] is False
    finally:
        omega.ai_orchestrator_batch_runtime.close()
        omega.execution_function_runtime.tasks.close()
        kernel.close()


def test_domain_records_are_isolated_and_lifecycle_transitions_are_checked():
    runtime = AIOrchestratorBatchRuntime(":memory:")
    try:
        created = runtime.execute(
            "ai_orchestrator.007.002",
            {"content": "project memory", "tags": ["project"], "data": {}},
            "tenant-a",
        )
        record_id = created["result"]["record_id"]
        with pytest.raises(KeyError):
            runtime.execute(
                "ai_orchestrator.007.023", {"record_id": record_id}, "tenant-a"
            )
        scheduled = runtime.execute(
            "ai_orchestrator.005.002",
            {"title": "Project task", "data": {"title": "Project task"}},
            "tenant-a",
        )
        task_id = scheduled["result"]["record_id"]
        planned = runtime.execute(
            "ai_orchestrator.005.006",
            {"record_id": task_id, "scheduled_at": "2026-12-26T09:00:00+01:00"},
            "tenant-a",
        )
        assert planned["status"] == "planned"
        cancelled = runtime.execute(
            "ai_orchestrator.005.009", {"record_id": task_id}, "tenant-a"
        )
        assert cancelled["status"] == "cancelled"
        with pytest.raises(ValueError):
            runtime.execute(
                "ai_orchestrator.005.008", {"record_id": task_id}, "tenant-a"
            )
    finally:
        runtime.close()


def test_scheduler_plugin_memory_and_tool_have_distinct_pretest_contracts():
    runtime = AIOrchestratorBatchRuntime(":memory:")
    try:
        overdue = runtime.execute(
            "ai_orchestrator.005.010",
            {"due_at": "2020-01-01T00:00:00+00:00"}, "tenant-a",
        )
        assert overdue["result"]["status"] == "deadline_checked"
        assert overdue["result"]["is_overdue"] is True

        compatibility = runtime.execute(
            "ai_orchestrator.006.190",
            {"required_capabilities": ["chat", "files"],
             "available_capabilities": ["chat"]}, "tenant-a",
        )
        assert compatibility["result"]["status"] == "incompatible"
        assert compatibility["result"]["missing_capabilities"] == ["files"]

        memory = runtime.execute(
            "ai_orchestrator.007.242",
            {"content": "contract negotiation notes", "tags": ["legal", "contract"],
             "data": {}}, "tenant-a",
        )
        memory_id = memory["result"]["record_id"]
        relevance = runtime.execute(
            "ai_orchestrator.007.252",
            {"query": "contract", "record_id": memory_id}, "tenant-a",
        )
        assert relevance["result"]["matches"][0]["record_id"] == memory_id

        schema = runtime.execute(
            "ai_orchestrator.008.190",
            {"input_schema": {"type": "object", "required": ["name"],
                              "properties": {"name": {"type": "string"}}},
             "arguments": {}}, "tenant-a",
        )
        assert schema["result"]["status"] == "schema_invalid"
        assert schema["result"]["missing"] == ["name"]
    finally:
        runtime.close()


def test_runtime_rejects_caller_supplied_actor_identity():
    runtime = AIOrchestratorBatchRuntime(":memory:")
    try:
        with pytest.raises(ValueError, match="actor identity"):
            runtime.execute(
                "ai_orchestrator.005.001", {"title": "test", "actor": "forged"},
                "tenant-a",
            )
    finally:
        runtime.close()


def test_scheduler_conflicts_and_plugin_route_recommendations():
    runtime = AIOrchestratorBatchRuntime(":memory:")
    try:
        reservation = runtime.execute(
            "ai_orchestrator.005.242",
            {"data": {"resource_id": "room-a",
                      "start_at": "2026-12-26T10:00:00+01:00",
                      "end_at": "2026-12-26T11:00:00+01:00"}},
            "tenant-a",
        )
        assert reservation["result"]["record_id"]
        simulation = runtime.execute(
            "ai_orchestrator.005.253",
            {"resource_id": "room-a",
             "start_at": "2026-12-26T10:30:00+01:00",
             "end_at": "2026-12-26T11:30:00+01:00"},
            "tenant-a",
        )
        assert simulation["result"]["conflict_detected"] is True

        route = runtime.execute(
            "ai_orchestrator.006.013",
            {"required_capabilities": ["chat"],
             "candidates": [
                 {"provider_id": "provider-low", "health": "healthy",
                  "capabilities": ["chat"], "priority": 1},
                 {"provider_id": "provider-high", "health": "healthy",
                  "capabilities": ["chat", "files"], "priority": 9},
                 {"provider_id": "provider-down", "health": "offline",
                  "capabilities": ["chat"], "priority": 100},
             ]},
            "tenant-a",
        )
        assert route["result"]["recommended_provider"] == "provider-high"
        assert route["result"]["selected_provider"] is None
        assert route["external_dispatch"] is False
    finally:
        runtime.close()


def test_memory_archive_restore_and_erasure_remove_searchable_content():
    runtime = AIOrchestratorBatchRuntime(":memory:")
    try:
        created = runtime.execute(
            "ai_orchestrator.007.002",
            {"content": "confidential project phrase", "tags": ["private"], "data": {}},
            "tenant-a",
        )
        record_id = created["result"]["record_id"]
        archived = runtime.execute(
            "ai_orchestrator.007.007", {"record_id": record_id}, "tenant-a"
        )
        assert archived["status"] == "archived"
        hidden = runtime.execute(
            "ai_orchestrator.007.012", {"query": "confidential"}, "tenant-a"
        )
        assert hidden["result"]["matches"] == []
        restored = runtime.execute(
            "ai_orchestrator.007.008", {"record_id": record_id}, "tenant-a"
        )
        assert restored["status"] == "active"
        visible = runtime.execute(
            "ai_orchestrator.007.012", {"query": "confidential"}, "tenant-a"
        )
        assert visible["result"]["matches"][0]["record_id"] == record_id
        erased = runtime.execute(
            "ai_orchestrator.007.009", {"record_id": record_id}, "tenant-a"
        )
        assert erased["status"] == "deleted"
        search = runtime.execute(
            "ai_orchestrator.007.012", {"query": "confidential"}, "tenant-a"
        )
        assert search["result"]["matches"] == []
        with pytest.raises(KeyError):
            runtime.execute(
                "ai_orchestrator.007.003", {"record_id": record_id}, "tenant-a"
            )
    finally:
        runtime.close()


def test_record_result_updates_domain_record():
    runtime = AIOrchestratorBatchRuntime(":memory:")
    try:
        created = runtime.execute(
            "ai_orchestrator.005.002",
            {"data": {"title": "test task"}}, "tenant-a",
        )
        record_id = created["result"]["record_id"]
        recorded = runtime.execute(
            "ai_orchestrator.005.014",
            {"record_id": record_id, "result": {"outcome": "complete"}},
            "tenant-a",
        )
        assert recorded["status"] == "result_recorded"
        fetched = runtime.execute(
            "ai_orchestrator.005.003", {"record_id": record_id}, "tenant-a"
        )
        assert fetched["result"]["record"]["payload"]["last_result"]["outcome"] == "complete"
    finally:
        runtime.close()


def test_scheduler_rejects_timezone_ambiguous_datetime():
    runtime = AIOrchestratorBatchRuntime(":memory:")
    try:
        with pytest.raises(ValueError, match="timezone offset"):
            runtime.execute(
                "ai_orchestrator.005.010",
                {"due_at": "2026-12-26T10:00:00"}, "tenant-a",
            )
    finally:
        runtime.close()
