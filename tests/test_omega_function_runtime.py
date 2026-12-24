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
            f"{PICO_OMEGA_CENTRAL_BRAIN_ID}.016"
        )
        coverage = omega.list_subfunction_capabilities()

        assert result["status"] == "adapter_unavailable"
        assert result["executed"] is False
        assert result["required_adapter"] == "function_registry_write_adapter"\n        assert coverage["adapter_attached"] == 61\n        assert coverage["adapter_connected"] == 0\n        assert coverage["adapter_binding_pending"] == 61
        assert coverage["total"] == 100
        assert coverage["implemented"] > 0
        assert coverage["adapter_required"] == 100 - coverage["implemented"]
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
