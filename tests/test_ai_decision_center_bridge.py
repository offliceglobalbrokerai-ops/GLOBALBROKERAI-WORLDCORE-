from types import SimpleNamespace

from worldcore.ai.capability_runtime import CapabilityExecutionRuntime
from worldcore.kernel import Kernel
from worldcore.omega import OmegaControlPlane


def test_ai_orchestrator_lists_and_executes_002_decision_center(tmp_path):
    kernel = Kernel(tmp_path / "ai-decision-bridge.db")
    try:
        omega = OmegaControlPlane(kernel)
        bridge = SimpleNamespace(omega_control_plane=omega)

        catalog = CapabilityExecutionRuntime.list_decision_center_capabilities(bridge)
        assert len(catalog) == 500
        assert catalog[0]["subfunction_id"] == "002.001"

        result = CapabilityExecutionRuntime.execute_decision_center_capability(
            bridge,
            "002.001",
            tenant_id="bridge-tenant",
            case_id="bridge-case",
            payload={"subject": "Bridge integration", "owner": "operator", "source": "test"},
        )
        assert result["result"]["registered"] is True
        assert result["execution_authorized"] is False
    finally:
        kernel.close()


def test_ai_orchestrator_routes_connected_002_capability_chain(tmp_path):
    kernel = Kernel(tmp_path / "ai-decision-chain.db")
    try:
        omega = OmegaControlPlane(kernel)
        bridge = SimpleNamespace(omega_control_plane=omega)
        result = CapabilityExecutionRuntime.execute_decision_center_chain(
            bridge,
            ["002.001", "002.002", "002.003"],
            tenant_id="bridge-tenant",
            case_id="bridge-chain",
            payload={"subject": "Chain integration", "owner": "operator", "source": "test"},
        )
        assert result["executed_count"] == 3
        assert result["final_state"]["revision"] == 3
    finally:
        kernel.close()
