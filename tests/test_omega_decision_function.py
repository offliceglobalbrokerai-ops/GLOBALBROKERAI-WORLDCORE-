from worldcore.kernel import Kernel
from worldcore.omega import OmegaControlPlane
from worldcore.omega_decision_function import OMEGA_DECISION_CENTER_ID


def test_decision_center_has_100_linked_subfunctions(tmp_path):
    kernel = Kernel(tmp_path / "omega-decision-center.db")
    try:
        omega = OmegaControlPlane(kernel)
        catalog = omega.list_decision_functions()
        assert catalog["validation"]["valid"] is True
        assert catalog["validation"]["subfunction_count"] == 100
        assert catalog["validation"]["linked_count"] == 100
        assert catalog["parent"]["function_id"] == OMEGA_DECISION_CENTER_ID
        assert [item["sequence"] for item in catalog["subfunctions"]] == list(range(1, 101))
        assert all(item["parent_function_id"] == OMEGA_DECISION_CENTER_ID
                   for item in catalog["subfunctions"])
    finally:
        kernel.close()


def test_decision_center_routes_evaluation_to_existing_decision_engine(tmp_path):
    kernel = Kernel(tmp_path / "omega-decision-runtime.db")
    try:
        omega = OmegaControlPlane(kernel)
        result = omega.execute_decision_subfunction(
            f"{OMEGA_DECISION_CENTER_ID}.001",
            {
                "subject": "Choose a deployment option",
                "options": [
                    {"option_id": "a", "title": "Local staged rollout", "impact": 4,
                     "confidence": 0.9, "reversibility": 5, "risk": 1, "cost": 10,
                     "evidence_refs": ["test:evidence:a"]},
                    {"option_id": "b", "title": "Immediate global rollout", "impact": 5,
                     "confidence": 0.6, "reversibility": 1, "risk": 5, "cost": 20,
                     "evidence_refs": ["test:evidence:b"]},
                ],
            },
        )
        assert result["status"] == "completed"
        assert result["executed"] is True
        assert result["result"]["execution_authorized"] is False
        assert result["result"]["human_decision_required"] is True
    finally:
        kernel.close()


def test_decision_center_analysis_is_implemented_and_approval_is_gated(tmp_path):
    kernel = Kernel(tmp_path / "omega-decision-gates.db")
    try:
        omega = OmegaControlPlane(kernel)
        analysis = omega.execute_decision_subfunction(
            f"{OMEGA_DECISION_CENTER_ID}.050",
            {"subject": "Deployment", "options": [
                {"option_id": "a", "impact": 4, "risk": 2, "cost": 10},
                {"option_id": "b", "impact": 3, "risk": 1, "cost": 8},
            ]},
        )
        assert analysis["status"] == "completed"
        assert analysis["executed"] is True
        assert analysis["execution_authorized"] is False
        approval = omega.execute_decision_subfunction(
            f"{OMEGA_DECISION_CENTER_ID}.070", {"case_id": "case-1", "approver": "operator"}
        )
        assert approval["status"] == "identity_provider_required"
        assert approval["executed"] is False
        assert approval["execution_authorized"] is False
        coverage = omega.list_decision_function_capabilities()
        assert coverage["total"] == 100
        assert coverage["implemented"] == 100
        assert coverage["adapter_required"] == 0
        assert coverage["approval_gated"] == 13
        assert coverage["external_identity_provider_required"] == 9
    finally:
        kernel.close()


def test_decision_center_self_check(tmp_path):
    kernel = Kernel(tmp_path / "omega-decision-self-check.db")
    try:
        omega = OmegaControlPlane(kernel)
        result = omega.execute_decision_subfunction(
            f"{OMEGA_DECISION_CENTER_ID}.100"
        )
        assert result["status"] == "completed"
        assert result["result"]["valid"] is True
        assert result["result"]["links"]["linked_count"] == 100
        assert result["result"]["execution_authorized"] is False
    finally:
        kernel.close()



def test_decision_center_is_attached_to_unified_omega_function_catalog(tmp_path):
    kernel = Kernel(tmp_path / "omega-unified-functions.db")
    try:
        omega = OmegaControlPlane(kernel)
        catalog = omega.list_main_functions()
        assert catalog["all_links_valid"] is True
        assert catalog["main_function_count"] == 2
        assert catalog["total_subfunction_count"] == 200
        assert [item["function_id"] for item in catalog["main_functions"]] == [
            "pico.omega.central_brain",
            OMEGA_DECISION_CENTER_ID,
        ]
        decision_group = next(
            group for group in catalog["function_groups"]
            if group["parent"]["function_id"] == OMEGA_DECISION_CENTER_ID
        )
        assert len(decision_group["subfunctions"]) == 100
        assert all(
            item["parent_function_id"] == OMEGA_DECISION_CENTER_ID
            for item in decision_group["subfunctions"]
        )
    finally:
        kernel.close()



def test_decision_center_normalizes_and_validates_request(tmp_path):
    kernel = Kernel(tmp_path / "omega-decision-validation.db")
    try:
        omega = OmegaControlPlane(kernel)
        normalized = omega.execute_decision_subfunction(
            f"{OMEGA_DECISION_CENTER_ID}.002", {"subject": "  Choose   rollout  "}
        )
        assert normalized["result"]["subject"] == "Choose rollout"
        completeness = omega.execute_decision_subfunction(
            f"{OMEGA_DECISION_CENTER_ID}.003",
            {"subject": "Rollout", "options": [{"option_id": "a"}, {"option_id": "b"}]},
        )
        assert completeness["result"]["complete"] is True
    finally:
        kernel.close()


def test_decision_center_rejects_invalid_payloads(tmp_path):
    kernel = Kernel(tmp_path / "omega-decision-invalid.db")
    try:
        omega = OmegaControlPlane(kernel)
        try:
            omega.execute_decision_subfunction(
                f"{OMEGA_DECISION_CENTER_ID}.026", {"criteria": "not-a-list"}
            )
        except ValueError:
            pass
        else:
            raise AssertionError("invalid criteria payload must be rejected")
    finally:
        kernel.close()


def test_decision_center_persists_approval_case_and_requires_identity_provider(tmp_path):
    kernel = Kernel(tmp_path / "omega-approval-persistence.db")
    try:
        omega = OmegaControlPlane(kernel)
        created = omega.execute_decision_subfunction(
            f"{OMEGA_DECISION_CENTER_ID}.066",
            {"subject": "Production release", "decision_id": "decision-42"},
        )
        assert created["status"] == "completed"
        case_id = created["result"]["case"]["case_id"]
        assert omega.get_approval_case(case_id)["state"] == "pending"
        assert len(omega.list_approval_cases(state="pending")) == 1
        readback = omega.execute_decision_subfunction(
            f"{OMEGA_DECISION_CENTER_ID}.076", {"case_id": case_id}
        )
        assert readback["result"]["case"]["state"] == "pending"
        assert readback["result"]["valid"] is True
        blocked = omega.execute_decision_subfunction(
            f"{OMEGA_DECISION_CENTER_ID}.070", {"case_id": case_id}
        )
        assert blocked["status"] == "identity_provider_required"
        assert blocked["executed"] is False
        assert blocked["execution_authorized"] is False
    finally:
        kernel.close()


def test_decision_center_approval_requires_verified_scoped_identity(tmp_path):
    class VerifiedApprovalProvider:
        def verify_approval(self, payload):
            return {"verified": True, "approver_id": "reviewer-1",
                    "scopes": ["omega:approval:approve"]}

    kernel = Kernel(tmp_path / "omega-approval-verified.db")
    try:
        omega = OmegaControlPlane(kernel)
        created = omega.execute_decision_subfunction(
            f"{OMEGA_DECISION_CENTER_ID}.066", {"subject": "Release approval"}
        )
        case_id = created["result"]["case"]["case_id"]
        omega.bind_services({"approval_identity_provider": VerifiedApprovalProvider()})
        approved = omega.execute_decision_subfunction(
            f"{OMEGA_DECISION_CENTER_ID}.070", {"case_id": case_id}
        )
        assert approved["status"] == "completed"
        assert approved["result"]["status"] == "approved"
        assert approved["result"]["identity_verified"] is True
        assert approved["execution_authorized"] is False
        audit = omega.execute_decision_subfunction(
            f"{OMEGA_DECISION_CENTER_ID}.078", {"case_id": case_id}
        )
        assert audit["result"]["case"]["state"] == "approved"
        assert len(audit["result"]["history"]) == 2
    finally:
        kernel.close()