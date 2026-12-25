from worldcore.ai.central_coordination import CentralCoordinationRuntime
from worldcore.ai.coordination_evidence import CoordinationEvidenceStore
from worldcore.ai.orchestrator import AIOrchestrator
from worldcore.database import TaskStore
from worldcore.kernel import Kernel
from worldcore.omega import OmegaControlPlane


def _runtime(tmp_path):
    database_path = tmp_path / "orchestrator-omega-bridge.db"
    kernel = Kernel(database_path)
    omega = OmegaControlPlane(kernel)
    task_store = TaskStore(database_path)
    evidence = CoordinationEvidenceStore(database_path)
    runtime = CentralCoordinationRuntime(
        orchestrator=AIOrchestrator(),
        task_store=task_store,
        evidence_store=evidence,
        omega_control_plane=omega,
    )
    return kernel, runtime


def test_live_ai_orchestrator_lists_and_executes_002_decision_center(tmp_path):
    kernel, runtime = _runtime(tmp_path)
    try:
        catalog = runtime.list_decision_center_capabilities()
        assert len(catalog) == 500
        assert catalog[0]["subfunction_id"] == "002.001"
        assert catalog[-1]["subfunction_id"] == "002.500"

        result = runtime.execute_decision_center_capability(
            "002.001",
            tenant_id="bridge-tenant",
            case_id="bridge-case",
            payload={"subject": "Bridge integration", "owner": "operator", "source": "test"},
            expected_revision=0,
        )
        assert result["result"]["registered"] is True
        assert result["revision"] == 1
        assert result["execution_authorized"] is False
    finally:
        kernel.close()


def test_live_ai_orchestrator_routes_connected_002_capability_chain(tmp_path):
    kernel, runtime = _runtime(tmp_path)
    try:
        result = runtime.execute_decision_center_chain(
            ["002.001", "002.002", "002.003"],
            tenant_id="bridge-tenant",
            case_id="bridge-chain",
            payload={"subject": "Chain integration", "owner": "operator", "source": "test"},
        )
        assert result["executed_count"] == 3
        assert result["final_state"]["revision"] == 3
        assert result["final_state"]["state"]["last_subfunction_id"] == "002.003"
    finally:
        kernel.close()


def test_live_ai_orchestrator_preserves_stale_revision_guard(tmp_path):
    kernel, runtime = _runtime(tmp_path)
    try:
        runtime.execute_decision_center_capability(
            "002.001", tenant_id="bridge-tenant", case_id="revision-case",
            payload={"subject": "Revision", "owner": "operator", "source": "test"},
            expected_revision=0,
        )
        try:
            runtime.execute_decision_center_capability(
                "002.002", tenant_id="bridge-tenant", case_id="revision-case",
                payload={"subject": "Revision", "owner": "operator", "source": "test"},
                expected_revision=0,
            )
        except ValueError as exc:
            assert "revision conflict" in str(exc)
        else:
            raise AssertionError("stale revision must be rejected")
    finally:
        kernel.close()
