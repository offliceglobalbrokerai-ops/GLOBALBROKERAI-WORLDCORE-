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
        assert catalog["main_function_count"] == 3
        assert catalog["total_subfunction_count"] == 300
        assert catalog["all_links_valid"] is True
        validation = omega.validate_all_function_links()
        assert validation["valid"] is True
        assert validation["main_function_count"] == 3
        assert validation["total_subfunction_count"] == 300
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
