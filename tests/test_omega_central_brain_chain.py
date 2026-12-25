"""Readiness and ordered orchestration tests for the PICO–OMEGA 100-step chain."""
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


def test_omega_chain_executes_all_100_steps_and_resolves_previous_output(tmp_path, monkeypatch):
    kernel = Kernel(tmp_path / "omega-100-step-execution.db")
    try:
        omega = OmegaControlPlane(kernel)
        runtime = omega.subfunction_runtime
        calls = []

        def fake_execute(function_id, payload):
            calls.append((function_id, payload))
            return {
                "function_id": function_id,
                "status": "completed",
                "executed": True,
                "result": {"received": payload},
            }

        monkeypatch.setattr(runtime, "execute", fake_execute)
        payloads = {1: {"command": "start"}}
        for sequence in range(2, 101):
            payloads[sequence] = {
                "previous": {"$ref": "previous.result"}
            }

        result = omega.execute_chain(payloads)

        assert result["status"] == "completed"
        assert result["requested_count"] == 100
        assert result["completed_count"] == 100
        assert result["executed_count"] == 100
        assert len(result["results"]) == 100
        assert len(calls) == 100
        assert calls[1][1]["previous"] == {
            "received": {"command": "start"}
        }
        assert calls[-1][0] == f"{PICO_OMEGA_CENTRAL_BRAIN_ID}.100"
    finally:
        kernel.close()


def test_omega_chain_runs_real_native_steps_with_explicit_handoff(tmp_path):
    kernel = Kernel(tmp_path / "omega-native-chain.db")
    try:
        omega = OmegaControlPlane(kernel)
        result = omega.execute_chain(
            {
                1: {"command": "inspect OMEGA security"},
                2: {"command": {"$ref": "previous.result.command"}},
                3: {"command": {"$ref": "previous.result.command"}},
            },
            end_sequence=3,
        )

        assert result["status"] == "completed"
        assert result["completed_count"] == 3
        assert result["results"][0]["result"]["command"] == "inspect OMEGA security"
        assert result["results"][2]["result"]["domain"] == "security"
    finally:
        kernel.close()


def test_omega_chain_stops_when_a_step_payload_is_missing(tmp_path):
    kernel = Kernel(tmp_path / "omega-incomplete-chain.db")
    try:
        omega = OmegaControlPlane(kernel)
        result = omega.execute_chain(
            {1: {"command": "start"}},
            end_sequence=3,
        )

        assert result["status"] == "blocked_missing_payload"
        assert result["completed_count"] == 0
        assert result["executed_count"] == 0
        assert result["stopped_at"] == 2
        assert result["missing_sequences"] == [2, 3]
        assert result["results"][0]["executed"] is False
    finally:
        kernel.close()
