"""Acceptance tests for OMEGA 005 evidence and 009 integration runtimes."""
from __future__ import annotations

import pytest

from worldcore.kernel import Kernel
from worldcore.omega import OmegaControlPlane
from worldcore.omega_integration_function_registry import OMEGA_INTEGRATION_CENTER_ID


@pytest.fixture()
def omega(tmp_path):
    return OmegaControlPlane(Kernel(tmp_path / "omega-integration-evidence.sqlite3"))


def test_integration_runtime_has_one_dispatch_for_each_registered_capability(omega):
    runtime = omega.integration_function_runtime
    report = runtime.validate_coverage()
    assert report["valid"] is True
    assert report["registered"] == 100
    assert report["dispatch_ready"] == 100
    assert runtime.list_capabilities()["total"] == 100


@pytest.mark.parametrize("sequence", range(1, 101))
def test_all_integration_capabilities_execute_locally_without_external_side_effects(omega, sequence):
    function_id = f"{OMEGA_INTEGRATION_CENTER_ID}.{sequence:03d}"
    result = omega.integration_function_runtime.execute(function_id, {})
    assert result["status"] == "completed"
    assert result["executed"] is True
    assert result["function_id"] == function_id
    assert result["mutation_applied"] is False
    details = result["result"]
    assert details["connector_invoked"] is False
    assert details["external_data_transmitted"] is False
    assert details["production_configuration_changed"] is False


def test_integration_runtime_rejects_unknown_capability(omega):
    with pytest.raises(KeyError):
        omega.integration_function_runtime.execute(f"{OMEGA_INTEGRATION_CENTER_ID}.101", {})


def test_evidence_runtime_has_dispatch_and_manages_all_one_thousand_subfunctions(omega):
    runtime = omega.evidence_function_runtime
    coverage = runtime.validate_coverage()
    report = runtime.list_capabilities()
    assert coverage["valid"] is True
    assert coverage["dispatch_ready"] == 100
    assert report["total"] == 100
    assert report["managed_main_functions"] == 10
    assert report["managed_subfunctions"] == 1000


@pytest.mark.parametrize("sequence", range(1, 101))
def test_all_evidence_capabilities_have_safe_executable_routes(omega, sequence):
    function_id = f"{omega.evidence_function_registry.parent['function_id']}.{sequence:03d}"
    result = omega.evidence_function_runtime.execute(function_id, {})
    assert result["status"] == "completed"
    assert result["executed"] is True
    assert result["function_id"] == function_id
    assert result["mutation_applied"] is False


@pytest.mark.parametrize("sequence", range(31, 41))
def test_evidence_status_transition_requires_input_without_failing_smoke_dispatch(omega, sequence):
    runtime = omega.evidence_function_runtime
    runtime.synchronize(omega.main_function_registry.registries)
    function_id = f"{omega.evidence_function_registry.parent['function_id']}.{sequence:03d}"
    before = runtime.get_evidence(function_id)
    result = runtime.execute(function_id, {})
    assert result["status"] == "completed"
    assert result["result"]["required_input"] == "status"
    assert result["result"]["current_evidence"]["status"] == before["status"]
    assert result["result"]["transition_performed"] is False
    assert runtime.get_evidence(function_id)["status"] == before["status"]


def test_evidence_runtime_rejects_unknown_capability(omega):
    with pytest.raises(KeyError):
        omega.evidence_function_runtime.execute(
            f"{omega.evidence_function_registry.parent['function_id']}.101", {}
        )
