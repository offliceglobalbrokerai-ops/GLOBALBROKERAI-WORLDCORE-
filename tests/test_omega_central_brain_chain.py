"""Readiness checks for the ordered 100-step PICO–OMEGA function chain.

This test verifies dispatchability and exercises the chain entry and terminal
self-check. It deliberately does not claim that arbitrary outputs from one
subfunction are valid inputs for the next; that requires explicit contracts
for each operation.
"""
from worldcore.kernel import Kernel
from worldcore.omega import OmegaControlPlane
from worldcore.omega_function_registry import PICO_OMEGA_CENTRAL_BRAIN_ID


def test_omega_central_brain_100_step_chain_is_ordered_and_dispatchable(tmp_path):
    kernel = Kernel(tmp_path / "omega-100-step-chain.db")
    try:
        omega = OmegaControlPlane(kernel)
        runtime = omega.subfunction_runtime
        capabilities = runtime.list_capabilities()
        entries = capabilities["capabilities"]

        assert capabilities["total"] == 100
        assert [item["sequence"] for item in entries] == list(range(1, 101))
        assert all(
            item["parent_function_id"] == PICO_OMEGA_CENTRAL_BRAIN_ID
            for item in entries
        )

        adapter_status = {
            item["sequence"]: item["status"]
            for item in capabilities["adapters"]["adapters"]
        }
        for item in entries:
            sequence = item["sequence"]
            if sequence in runtime._handlers:
                assert item["execution_status"] == "implemented"
            else:
                assert adapter_status[sequence] == "connected"
                assert item["execution_status"] == "adapter_connected"

        entry = omega.execute_subfunction(
            f"{PICO_OMEGA_CENTRAL_BRAIN_ID}.001",
            {"command": "run OMEGA chain readiness check"},
        )
        assert entry["status"] == "completed"
        assert entry["executed"] is True
        assert entry["result"]["command"] == "run OMEGA chain readiness check"

        terminal = omega.execute_subfunction(
            f"{PICO_OMEGA_CENTRAL_BRAIN_ID}.100"
        )
        assert terminal["status"] == "completed"
        assert terminal["result"]["valid"] is True
        assert terminal["result"]["links"]["linked_count"] == 100
    finally:
        kernel.close()
