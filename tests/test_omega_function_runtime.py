from worldcore.kernel import Kernel
from worldcore.omega import OmegaControlPlane
from worldcore.omega_function_registry import PICO_OMEGA_CENTRAL_BRAIN_ID


def test_runtime_executes_native_request_analysis_and_self_check(tmp_path):
    kernel = Kernel(tmp_path / "omega-runtime.db")
    try:
        omega = OmegaControlPlane(kernel)
        command = f"{PICO_OMEGA_CENTRAL_BRAIN_ID}.003"
        result = omega.execute_subfunction(command, {"command": "analyze kernel security incident"})

        assert result["status"] == "completed"
        assert result["executed"] is True
        assert result["result"]["domain"] == "security"
        assert result["result"]["risk_level"] == "standard"

        self_check = omega.execute_subfunction(
            f"{PICO_OMEGA_CENTRAL_BRAIN_ID}.100"
        )
        assert self_check["status"] == "completed"
        assert self_check["result"]["valid"] is True
        assert self_check["result"]["links"]["linked_count"] == 100
    finally:
        kernel.close()


def test_runtime_gates_capabilities_without_required_adapters(tmp_path):
    kernel = Kernel(tmp_path / "omega-adapters.db")
    try:
        omega = OmegaControlPlane(kernel)
        result = omega.execute_subfunction(
            f"{PICO_OMEGA_CENTRAL_BRAIN_ID}.016",
            {"function_id": "pico.omega.extension.test",
             "parent_function_id": PICO_OMEGA_CENTRAL_BRAIN_ID,
             "name": "Test extension capability"},
        )
        coverage = omega.list_subfunction_capabilities()

        assert result["status"] == "completed"
        assert result["executed"] is True
        assert result["result"]["function_id"] == "pico.omega.extension.test"
        assert coverage["adapter_attached"] == 61
        assert coverage["adapter_connected"] == 61
        assert coverage["adapter_binding_pending"] == 0
        assert coverage["total"] == 100
        assert coverage["implemented"] > 0
        assert coverage["adapter_required"] == 0
        assert coverage["implemented"] + coverage["adapter_attached"] == 100
    finally:
        kernel.close()


def test_runtime_rejects_unknown_subfunction_and_invalid_payload(tmp_path):
    kernel = Kernel(tmp_path / "omega-validation.db")
    try:
        omega = OmegaControlPlane(kernel)
        try:
            omega.execute_subfunction("unknown.function")
        except KeyError:
            pass
        else:
            raise AssertionError("unknown subfunction must be rejected")

        try:
            omega.execute_subfunction(
                f"{PICO_OMEGA_CENTRAL_BRAIN_ID}.001", {"command": ""}
            )
        except ValueError:
            pass
        else:
            raise AssertionError("empty commands must be rejected")
    finally:
        kernel.close()



def test_native_agent_adapter_enqueues_and_lists_work(tmp_path):
    kernel = Kernel(tmp_path / "omega-agent-adapter.db")
    try:
        omega = OmegaControlPlane(kernel)
        created = omega.execute_subfunction(
            f"{PICO_OMEGA_CENTRAL_BRAIN_ID}.022",
            {"task_id": "adapter-test-001", "agent_id": "agent-01",
             "objective": "Verify OMEGA native adapter wiring"},
        )
        assert created["status"] == "completed"
        assert created["executed"] is True
        assert created["result"]["state"] == "queued"

        listed = omega.execute_subfunction(
            f"{PICO_OMEGA_CENTRAL_BRAIN_ID}.029", {"limit": 10}
        )
        assert listed["status"] == "completed"
        assert any(task["task_id"] == "adapter-test-001"
                   for task in listed["result"]["tasks"])
    finally:
        kernel.close()



def test_remaining_adapter_services_are_bound_and_fail_closed(tmp_path):
    kernel = Kernel(tmp_path / "omega-remaining-adapters.db")
    try:
        omega = OmegaControlPlane(kernel)
        coverage = omega.list_subfunction_capabilities()
        assert coverage["adapter_attached"] == 61
        assert coverage["adapter_connected"] == 61
        assert coverage["adapter_binding_pending"] == 0

        identity = omega.execute_subfunction(
            f"{PICO_OMEGA_CENTRAL_BRAIN_ID}.054",
            {"subject": "user-123", "issuer": "unconfigured-issuer", "claims": {"role": "user"}},
        )
        assert identity["status"] == "completed"
        assert identity["result"]["verified"] is False

        connector = omega.execute_subfunction(
            f"{PICO_OMEGA_CENTRAL_BRAIN_ID}.085",
            {"connector_id": "test-provider", "provider": "example-provider",
             "capabilities": ["read"]},
        )
        assert connector["result"]["status"] == "configured_not_connected"

        sync = omega.execute_subfunction(
            f"{PICO_OMEGA_CENTRAL_BRAIN_ID}.089",
            {"connector_id": "test-provider"},
        )
        assert sync["result"]["status"] == "blocked_not_connected"
        assert sync["result"]["synchronized"] is False

        tests = omega.execute_subfunction(
            f"{PICO_OMEGA_CENTRAL_BRAIN_ID}.094",
            {"results": [{"status": "passed"}, {"status": "failed"}]},
        )
        assert tests["result"]["counts"]["passed"] == 1
        assert tests["result"]["counts"]["failed"] == 1
        assert tests["result"]["executed_by_omega"] is False
    finally:
        kernel.close()



def test_runtime_has_exact_executable_dispatch_for_all_100_subfunctions(tmp_path):
    kernel = Kernel(tmp_path / "omega-complete-coverage.db")
    try:
        omega = OmegaControlPlane(kernel)
        runtime = omega.subfunction_runtime
        coverage = runtime.validate_coverage()
        capabilities = runtime.list_capabilities()

        assert coverage == {
            "valid": True,
            "registered": 100,
            "native_handlers": 39,
            "adapter_handlers": 61,
            "dispatchable": 100,
            "unmapped": [],
        }
        assert capabilities["dispatch_ready"] == 100
        assert capabilities["dispatch_unmapped"] == 0
        assert all(
            item["execution_status"] in {"implemented", "adapter_connected"}
            for item in capabilities["capabilities"]
        )
    finally:
        kernel.close()
