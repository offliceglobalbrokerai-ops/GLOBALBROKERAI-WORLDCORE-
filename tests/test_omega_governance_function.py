"""Tests for the third OMEGA Governance and Security Center."""
import pytest

from worldcore.kernel import Kernel
from worldcore.omega import OmegaControlPlane
from worldcore.omega_governance_function import OMEGA_GOVERNANCE_CENTER_ID


def test_governance_registry_has_100_linked_subfunctions(tmp_path):
    kernel = Kernel(tmp_path / "governance-registry.db")
    try:
        omega = OmegaControlPlane(kernel)
        catalog = omega.list_governance_functions()
        assert catalog["validation"]["valid"] is True
        assert len(catalog["subfunctions"]) == 100
        assert [item["sequence"] for item in catalog["subfunctions"]] == list(range(1, 101))
        assert all(item["parent_function_id"] == OMEGA_GOVERNANCE_CENTER_ID
                   for item in catalog["subfunctions"])
    finally:
        kernel.close()


def test_governance_is_connected_to_global_omega_catalog(tmp_path):
    kernel = Kernel(tmp_path / "governance-global-catalog.db")
    try:
        omega = OmegaControlPlane(kernel)
        catalog = omega.list_functions()
        assert catalog["main_function_count"] == 8
        assert catalog["total_subfunction_count"] == 800
        assert catalog["all_links_valid"] is True
        validation = omega.validate_all_function_links()
        assert validation["valid"] is True
        assert validation["main_function_count"] == 8
        assert validation["total_subfunction_count"] == 800
    finally:
        kernel.close()


def test_governance_runtime_inspects_live_kernel_state(tmp_path):
    kernel = Kernel(tmp_path / "governance-runtime.db")
    try:
        omega = OmegaControlPlane(kernel)
        modules = omega.execute_governance_subfunction(
            f"{OMEGA_GOVERNANCE_CENTER_ID}.011"
        )
        assert modules["status"] == "completed"
        assert modules["executed"] is True
        assert modules["mutation_applied"] is False
        assert any(item["module_id"] == omega.module_id
                   for item in modules["result"]["modules"])

        audit = omega.execute_governance_subfunction(
            f"{OMEGA_GOVERNANCE_CENTER_ID}.077"
        )
        assert audit["result"]["audit_integrity"]["ok"] is True
    finally:
        kernel.close()


def test_governance_policy_change_is_proposal_only(tmp_path):
    kernel = Kernel(tmp_path / "governance-policy.db")
    try:
        omega = OmegaControlPlane(kernel)
        result = omega.execute_governance_subfunction(
            f"{OMEGA_GOVERNANCE_CENTER_ID}.066",
            {"module_id": "example.module", "capability": "example:write", "action": "grant"},
        )
        assert result["result"]["applied"] is False
        assert result["result"]["status"] == "blocked_requires_separate_authorized_change"
        assert kernel.policy.is_allowed("example.module", "example:write") is False
    finally:
        kernel.close()


def test_governance_rejects_unknown_function_and_invalid_payload(tmp_path):
    kernel = Kernel(tmp_path / "governance-validation.db")
    try:
        omega = OmegaControlPlane(kernel)
        with pytest.raises(KeyError):
            omega.execute_governance_subfunction("omega.governance_security_center.101")
        with pytest.raises(ValueError):
            omega.execute_governance_subfunction(
                f"{OMEGA_GOVERNANCE_CENTER_ID}.066",
                {"module_id": 1, "capability": "x", "action": "grant"},
            )
    finally:
        kernel.close()



def test_governance_capabilities_report_dispatch_and_shared_handlers(tmp_path):
    kernel = Kernel(tmp_path / "governance-capabilities.db")
    try:
        omega = OmegaControlPlane(kernel)
        capabilities = omega.governance_function_runtime.list_capabilities()
        assert capabilities["registered"] == 100
        assert capabilities["dispatch_ready"] == 100
        assert capabilities["distinct_shared_handler_families"] == 12
        assert capabilities["execution_mode"] == "shared_read_only_inspection_handlers"
        assert "implemented" not in capabilities
        assert all(item["handler_family"] for item in capabilities["capabilities"])
        assert capabilities["policy_mutations_enabled"] is False
    finally:
        kernel.close()


def test_governance_rejects_malformed_request_fields_and_action(tmp_path):
    kernel = Kernel(tmp_path / "governance-malformed-input.db")
    try:
        omega = OmegaControlPlane(kernel)
        request_id = f"{OMEGA_GOVERNANCE_CENTER_ID}.001"
        with pytest.raises(ValueError):
            omega.execute_governance_subfunction(request_id, {"scope": ["invalid"]})
        with pytest.raises(ValueError):
            omega.execute_governance_subfunction(request_id, {1: "invalid"})
        proposal_id = f"{OMEGA_GOVERNANCE_CENTER_ID}.066"
        with pytest.raises(ValueError):
            omega.execute_governance_subfunction(
                proposal_id,
                {"module_id": "example.module", "capability": "example:write",
                 "action": ["grant"]},
            )
    finally:
        kernel.close()



def test_governance_final_self_checks_return_coverage_without_mutation(tmp_path):
    kernel = Kernel(tmp_path / "governance-self-checks.db")
    try:
        omega = OmegaControlPlane(kernel)
        for sequence in (99, 100):
            result = omega.execute_governance_subfunction(
                f"{OMEGA_GOVERNANCE_CENTER_ID}.{sequence:03d}"
            )
            assert result["status"] == "completed"
            assert result["mutation_applied"] is False
            if sequence == 99:
                assert result["result"]["capability_coverage"] == 100
                assert result["result"]["distinct_shared_handler_families"] == 12
            else:
                assert result["result"]["capabilities"]["dispatch_ready"] == 100
    finally:
        kernel.close()
