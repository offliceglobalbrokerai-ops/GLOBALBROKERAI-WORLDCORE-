"""Tests for OMEGA-wide subfunction evidence and control."""
import pytest
from worldcore.kernel import Kernel
from worldcore.omega import OmegaControlPlane
from worldcore.omega_evidence_function_registry import OMEGA_EVIDENCE_CENTER_ID

def test_evidence_registry_has_100_linked_subfunctions(tmp_path):
    kernel = Kernel(tmp_path / "evidence-registry.db")
    try:
        omega = OmegaControlPlane(kernel)
        catalog = omega.list_evidence_functions()
        assert catalog["validation"]["valid"] is True
        assert len(catalog["subfunctions"]) == 100
        assert [x["sequence"] for x in catalog["subfunctions"]] == list(range(1, 101))
        assert all(x["parent_function_id"] == OMEGA_EVIDENCE_CENTER_ID for x in catalog["subfunctions"])
    finally:
        kernel.close()

def test_evidence_center_manages_all_1000_subfunctions(tmp_path):
    kernel = Kernel(tmp_path / "evidence-global.db")
    try:
        omega = OmegaControlPlane(kernel)
        catalog = omega.list_functions()
        assert catalog["main_function_count"] == 10
        assert catalog["total_subfunction_count"] == 1000
        assert catalog["all_links_valid"] is True
        assert all(
            group["parent"]["evidence_controller"] == OMEGA_EVIDENCE_CENTER_ID
            for group in catalog["function_groups"]
        )
        links = omega.validate_subfunction_evidence_links()
        assert links["valid"] is True
        assert links["expected_count"] == 1000
        assert links["evidence_count"] == 1000
        evidence = omega.synchronize_subfunction_evidence()
        assert evidence["registered_count"] == 1000
        assert evidence["evidence_count"] == 1000
        assert evidence["main_function_count"] == 10
        assert evidence["expected_subfunction_count"] == 1000
        assert evidence["coverage_valid"] is True
        assert set(evidence["subfunctions_per_main"].values()) == {100}
        capabilities = omega.list_evidence_function_capabilities()
        assert capabilities["managed_scope"] == "all_omega_subfunctions"
        assert capabilities["managed_main_functions"] == 10
        assert capabilities["managed_subfunctions"] == 1000
        assert capabilities["subfunctions_per_main"] == 100
        assert len(omega.list_subfunction_evidence()) == 1000
    finally:
        kernel.close()

def test_evidence_status_lifecycle_is_persistent_and_audited(tmp_path):
    database = tmp_path / "evidence-lifecycle.db"
    kernel = Kernel(database)
    try:
        omega = OmegaControlPlane(kernel)
        omega.synchronize_subfunction_evidence()
        function_id = "pico.omega.central_brain.001"
        active = omega.transition_subfunction_evidence(function_id, "active", "operator", "approved")
        assert active["status"] == "active"
        assert len(omega.subfunction_evidence_history(function_id)) == 1
        assert any(x["function_id"] == function_id for x in omega.list_subfunction_evidence(status="active"))
    finally:
        kernel.close()
    reopened = Kernel(database)
    try:
        omega = OmegaControlPlane(reopened)
        assert omega.get_subfunction_evidence(function_id)["status"] == "active"
    finally:
        reopened.close()

def test_evidence_sync_refreshes_metadata_without_resetting_lifecycle(tmp_path):
    kernel = Kernel(tmp_path / "evidence-reconcile.db")
    try:
        omega = OmegaControlPlane(kernel)
        function_id = "pico.omega.central_brain.001"
        omega.transition_subfunction_evidence(function_id, "active", "operator", "approved")
        result = omega.synchronize_subfunction_evidence()
        evidence = omega.get_subfunction_evidence(function_id)
        assert result["registered_count"] == 1000
        assert result["created_count"] == 0
        assert result["refreshed_count"] == 1000
        assert evidence["status"] == "active"
        assert evidence["metadata"]["function_id"] == function_id
        assert evidence["metadata"]["name"]
    finally:
        kernel.close()


def test_decision_governance_and_execution_are_recorded_in_shared_evidence(tmp_path):
    kernel = Kernel(tmp_path / "evidence-activity.db")
    try:
        omega = OmegaControlPlane(kernel)
        decision_id = "omega.decision_center.002"
        governance_id = "omega.governance_security_center.001"
        execution_id = "omega.execution_operations_center.001"

        omega.execute_decision_subfunction(decision_id, {"subject": "Evidence integration"})
        omega.execute_governance_subfunction(governance_id, {"subject": "Evidence integration"})
        omega.execute_execution_subfunction(execution_id, {"title": "Evidence integration task"})

        for function_id in (decision_id, governance_id, execution_id):
            activity = omega.subfunction_evidence_activity(function_id)
            assert len(activity) == 1
            assert activity[0]["function_id"] == function_id
            assert activity[0]["outcome"] == "completed"
    finally:
        kernel.close()


def test_central_brain_planning_and_runtime_are_recorded_in_shared_evidence(tmp_path):
    kernel = Kernel(tmp_path / "evidence-central-brain.db")
    try:
        omega = OmegaControlPlane(kernel)
        plan = omega.plan_objective("Review the OMEGA architecture")
        plan_activity = omega.subfunction_evidence_activity(
            "pico.omega.central_brain.009"
        )
        assert len(plan_activity) == 1
        assert plan_activity[0]["operation"] == "central_brain.plan_objective"
        assert plan_activity[0]["outcome"] == plan["decision"]
        assert plan_activity[0]["details"]["execution_authorized"] is False

        check_id = "pico.omega.central_brain.100"
        result = omega.execute_subfunction(check_id)
        activity = omega.subfunction_evidence_activity(check_id)
        assert result["executed"] is True
        assert len(activity) == 1
        assert activity[0]["operation"] == "central_brain_subfunction.execute"
        assert activity[0]["outcome"] == "completed"
    finally:
        kernel.close()


def test_evidence_rejects_invalid_transitions_and_unknown_ids(tmp_path):
    kernel = Kernel(tmp_path / "evidence-invalid.db")
    try:
        omega = OmegaControlPlane(kernel)
        omega.synchronize_subfunction_evidence()
        with pytest.raises(ValueError):
            omega.transition_subfunction_evidence("pico.omega.central_brain.001", "completed")
        with pytest.raises(KeyError):
            omega.get_subfunction_evidence("unknown.subfunction")
    finally:
        kernel.close()
