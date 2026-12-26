"""Pre-test coverage for the 500-subfunction OMEGA Governance Center."""
import pytest

from worldcore.kernel import Kernel
from worldcore.omega import OmegaControlPlane
from worldcore.omega_governance_function import OMEGA_GOVERNANCE_CENTER_ID


def test_governance_registry_has_500_linked_subfunctions_in_25_groups(tmp_path):
    kernel = Kernel(tmp_path / "governance-registry.db")
    try:
        omega = OmegaControlPlane(kernel)
        catalog = omega.list_governance_functions()
        assert catalog["validation"]["valid"] is True
        assert catalog["validation"]["subfunction_count"] == 500
        assert len(catalog["subfunctions"]) == 500
        assert [item["sequence"] for item in catalog["subfunctions"]] == list(range(1, 501))
        assert len(omega.governance_function_registry.list_groups()) == 25
        assert all(item["parent_function_id"] == OMEGA_GOVERNANCE_CENTER_ID
                   for item in catalog["subfunctions"])
        assert len({item["function_id"] for item in catalog["subfunctions"]}) == 500
    finally:
        kernel.close()


def test_governance_is_connected_to_global_omega_catalog(tmp_path):
    kernel = Kernel(tmp_path / "governance-global-catalog.db")
    try:
        omega = OmegaControlPlane(kernel)
        catalog = omega.list_functions()
        assert catalog["main_function_count"] == 5
        assert catalog["total_subfunction_count"] == 1300
        assert catalog["all_links_valid"] is True
        validation = omega.validate_all_function_links()
        assert validation["valid"] is True
        assert validation["main_function_count"] == 5
        assert validation["total_subfunction_count"] == 1300
    finally:
        kernel.close()


def test_governance_runtime_inspects_live_kernel_state(tmp_path):
    kernel = Kernel(tmp_path / "governance-runtime.db")
    try:
        omega = OmegaControlPlane(kernel)
        modules = omega.execute_governance_subfunction(f"{OMEGA_GOVERNANCE_CENTER_ID}.121")
        assert modules["status"] == "completed"
        assert modules["executed"] is True
        assert modules["mutation_applied"] is False
        assert any(item["module_id"] == omega.module_id for item in modules["result"]["modules"])
        audit = omega.execute_governance_subfunction(f"{OMEGA_GOVERNANCE_CENTER_ID}.381")
        assert audit["result"]["audit_integrity"]["ok"] is True
    finally:
        kernel.close()


def test_all_500_subfunction_ids_dispatch_without_mutating_state(tmp_path):
    kernel = Kernel(tmp_path / "governance-500-dispatch.db")
    try:
        omega = OmegaControlPlane(kernel)
        runtime = omega.governance_function_runtime
        for sequence in range(1, 501):
            result = runtime.execute(
                f"{OMEGA_GOVERNANCE_CENTER_ID}.{sequence:03d}",
                {"subject": "pretest smoke"} if sequence <= 20 else {},
            )
            assert result["status"] == "completed"
            assert result["executed"] is True
            assert result["mutation_applied"] is False
            assert result["handler_id"]
        coverage = runtime.validate_coverage()
        assert coverage["dispatch_ready"] == 500
        assert coverage["group_count"] == 25
        assert coverage["distinct_handler_families"] == 25
    finally:
        kernel.close()


def test_every_governance_domain_has_a_dedicated_handler_family(tmp_path):
    kernel = Kernel(tmp_path / "governance-groups.db")
    try:
        omega = OmegaControlPlane(kernel)
        capabilities = omega.list_governance_function_capabilities()
        assert capabilities["registered"] == 500
        assert capabilities["group_count"] == 25
        assert capabilities["distinct_handler_families"] == 25
        assert capabilities["policy_mutations_enabled"] is False
        assert len({item["handler_id"] for item in capabilities["capabilities"]}) == 25
    finally:
        kernel.close()


def test_governance_policy_change_is_proposal_only(tmp_path):
    kernel = Kernel(tmp_path / "governance-policy.db")
    try:
        omega = OmegaControlPlane(kernel)
        result = omega.execute_governance_subfunction(
            f"{OMEGA_GOVERNANCE_CENTER_ID}.286",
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
            omega.execute_governance_subfunction(f"{OMEGA_GOVERNANCE_CENTER_ID}.501")
        with pytest.raises(ValueError):
            omega.execute_governance_subfunction(
                f"{OMEGA_GOVERNANCE_CENTER_ID}.286",
                {"module_id": 1, "capability": "x", "action": "grant"},
            )
        with pytest.raises(ValueError):
            omega.execute_governance_subfunction(
                f"{OMEGA_GOVERNANCE_CENTER_ID}.161", {"classification": "secret-ish"}
            )
        with pytest.raises(ValueError):
            omega.execute_governance_subfunction(
                f"{OMEGA_GOVERNANCE_CENTER_ID}.441", {"artifact_sha256": "bad"}
            )
    finally:
        kernel.close()


def test_governance_capabilities_report_read_only_dispatch(tmp_path):
    kernel = Kernel(tmp_path / "governance-capabilities.db")
    try:
        omega = OmegaControlPlane(kernel)
        capabilities = omega.governance_function_runtime.list_capabilities()
        assert capabilities["registered"] == 500
        assert capabilities["dispatch_ready"] == 500
        assert capabilities["distinct_handler_families"] == 25
        assert capabilities["execution_mode"] == "25_domain_handlers_read_only_inspection"
        assert capabilities["policy_mutations_enabled"] is False
        assert all(item["handler_id"] for item in capabilities["capabilities"])
    finally:
        kernel.close()


def test_governance_final_self_checks_return_coverage_without_mutation(tmp_path):
    kernel = Kernel(tmp_path / "governance-self-checks.db")
    try:
        omega = OmegaControlPlane(kernel)
        result = omega.execute_governance_subfunction(f"{OMEGA_GOVERNANCE_CENTER_ID}.500")
        assert result["status"] == "completed"
        assert result["mutation_applied"] is False
        assert result["result"]["dispatch_coverage"]["dispatch_ready"] == 500
        assert result["result"]["dispatch_coverage"]["group_count"] == 25
    finally:
        kernel.close()
