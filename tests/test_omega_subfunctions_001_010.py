"""Purpose-level acceptance tests for PICO–OMEGA Central Brain steps 001–010."""

from worldcore.kernel import Kernel
from worldcore.omega import OmegaControlPlane
from worldcore.omega_function_registry import PICO_OMEGA_CENTRAL_BRAIN_ID


def _run(omega, sequence, payload=None):
    return omega.execute_subfunction(
        f"{PICO_OMEGA_CENTRAL_BRAIN_ID}.{sequence:03d}", payload or {}
    )


def test_steps_001_to_004_have_distinct_receipt_normalization_analysis_and_classification(tmp_path):
    kernel = Kernel(tmp_path / "omega-purpose-001-004.db")
    try:
        omega = OmegaControlPlane(kernel)
        runtime = omega.subfunction_runtime
        coverage = runtime.validate_coverage()
        assert coverage["valid"] is True
        assert coverage["registered"] == 100
        assert coverage["adapter_handlers"] == 61
        assert isinstance(coverage["adapter_services_pending"], list)
        receipt = _run(omega, 1, {"command": "  inspect   security  ", "source": "test"})
        normalized = _run(omega, 2, {"command": "  inspect   security  "})
        analysis = _run(omega, 3, {"command": "inspect security"})
        classification = _run(omega, 4, {"command": "inspect security"})

        assert receipt["status"] == normalized["status"] == "completed"
        assert receipt["result"]["accepted"] is True
        assert receipt["result"]["command"] == "inspect security"
        assert receipt["result"]["source"] == "test"
        assert normalized["result"] == {"command": "inspect security", "length": 16}
        assert "plan" in analysis["result"]
        assert "request_type" in classification["result"]
        assert "plan" not in classification["result"]
        assert classification["result"]["execution_authorized"] is False
    finally:
        kernel.close()


def test_steps_005_and_006_resolve_target_and_validate_without_authorizing_execution(tmp_path):
    kernel = Kernel(tmp_path / "omega-purpose-005-006.db")
    try:
        omega = OmegaControlPlane(kernel)
        target = _run(omega, 5, {"command": "inspect security"})
        validation = _run(omega, 6, {"command": "inspect security"})

        assert target["status"] == validation["status"] == "completed"
        assert target["result"]["domain"] == "security"
        assert target["result"]["recommended_agent"]
        assert validation["result"]["valid"] is True
        assert validation["result"]["execution_authorized"] is False
    finally:
        kernel.close()


def test_steps_007_and_008_prioritize_and_decompose_tasks_without_dispatch(tmp_path):
    kernel = Kernel(tmp_path / "omega-purpose-007-008.db")
    try:
        omega = OmegaControlPlane(kernel)
        prioritized = _run(
            omega, 7,
            {"tasks": [
                {"task_id": "low", "priority": 1},
                {"task_id": "high", "priority": 9},
            ]},
        )
        decomposed = _run(omega, 8, {"command": "inspect security"})

        assert prioritized["status"] == "completed"
        assert prioritized["result"]["ranked_tasks"]
        assert decomposed["status"] == "completed"
        assert decomposed["result"]["objective"] == "inspect security"
        assert isinstance(decomposed["result"]["tasks"], list)
        assert decomposed["result"]["execution_authorized"] is False
    finally:
        kernel.close()


def test_steps_009_and_010_plan_and_schedule_without_starting_execution(tmp_path):
    kernel = Kernel(tmp_path / "omega-purpose-009-010.db")
    try:
        omega = OmegaControlPlane(kernel)
        plan = _run(omega, 9, {"command": "inspect security"})
        schedule = _run(omega, 10, {"command": "inspect security"})

        assert plan["status"] == schedule["status"] == "completed"
        assert plan["result"]["steps"]
        assert schedule["result"]["scheduled_step_count"] == len(schedule["result"]["schedule"])
        assert schedule["result"]["schedule"]
        assert all(item["state"] == "planned" for item in schedule["result"]["schedule"])
        assert all(item["execution_authorized"] is False for item in schedule["result"]["schedule"])
        assert schedule["result"]["execution_started"] is False
    finally:
        kernel.close()


def test_steps_001_to_010_reject_missing_or_invalid_required_inputs(tmp_path):
    kernel = Kernel(tmp_path / "omega-purpose-validation-001-010.db")
    try:
        omega = OmegaControlPlane(kernel)
        for sequence in (1, 2, 3, 4, 5, 6, 8, 9, 10):
            try:
                _run(omega, sequence, {"command": "   "})
            except ValueError:
                continue
            raise AssertionError(f"step {sequence:03d} must reject an empty command")

        try:
            _run(omega, 7, {"tasks": "not-a-list"})
        except ValueError:
            pass
        else:
            raise AssertionError("step 007 must reject a non-list tasks value")
    finally:
        kernel.close()
