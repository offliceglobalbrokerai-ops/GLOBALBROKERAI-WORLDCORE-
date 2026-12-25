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
        assert catalog["main_function_count"] == 8
        assert catalog["total_subfunction_count"] == 800
        assert [item["function_id"] for item in catalog["main_functions"]] == [
            "pico.omega.central_brain",
            OMEGA_DECISION_CENTER_ID,
            "omega.governance_security_center",
            "omega.execution_operations_center",
            "omega.evidence_subfunction_control_center",
            "omega.intelligence_evolution_center",
            "omega.autonomous_agent_workforce_center",
            "omega.resource_infrastructure_center",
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


def test_approval_store_enforces_transition_matrix_and_terminal_states(tmp_path):
    from worldcore.omega_decision_function import OmegaApprovalStore

    store = OmegaApprovalStore(str(tmp_path / "approval-transitions.db"))
    case = store.create("Transition test", {"source": "test"})
    case_id = case["case_id"]

    paused = store.transition(case_id, "pause", "reviewer", "paused")
    assert paused["state"] == "paused"
    resumed = store.transition(case_id, "resume", "reviewer", "pending")
    assert resumed["state"] == "pending"
    approved = store.transition(case_id, "approve", "reviewer", "approved")
    assert approved["state"] == "approved"

    import pytest
    with pytest.raises(ValueError, match="Invalid approval transition"):
        store.transition(case_id, "reject", "reviewer", "rejected")
    with pytest.raises(ValueError, match="Invalid approval transition"):
        store.transition(case_id, "resume", "reviewer", "pending")


def test_approval_expiration_is_timezone_aware_and_enforced_by_expiry_step(tmp_path):
    from datetime import datetime, timedelta, timezone
    import pytest
    from worldcore.omega_decision_function import OmegaApprovalStore

    store = OmegaApprovalStore(str(tmp_path / "approval-expiry.db"))
    with pytest.raises(ValueError, match="timezone"):
        store.create("Naive expiry", {}, (datetime.now() + timedelta(days=1)).isoformat())

    expired_at = (datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat()
    case = store.create("Expired approval", {}, expired_at)
    # The expiry worker is the explicit state transition; a read alone is non-mutating.
    assert case["state"] == "pending"
    assert datetime.fromisoformat(case["expires_at"]) <= datetime.now(timezone.utc)
    with pytest.raises(ValueError, match="has expired"):
        store.transition(case["case_id"], "approve", "reviewer", "approved")
    expired = store.transition(case["case_id"], "expired", "omega", "expired")
    assert expired["state"] == "expired"
    with pytest.raises(ValueError, match="Invalid approval transition"):
        store.transition(case["case_id"], "approve", "reviewer", "approved")


def test_approval_identity_scope_is_required_for_each_transition(tmp_path):
    import pytest

    class ScopedProvider:
        def verify_approval(self, payload):
            return {"verified": True, "approver_id": "reviewer-2",
                    "scopes": ["omega:approval:reject"]}

    kernel = Kernel(tmp_path / "approval-scope.db")
    try:
        omega = OmegaControlPlane(kernel)
        created = omega.execute_decision_subfunction(
            f"{OMEGA_DECISION_CENTER_ID}.066", {"subject": "Scoped decision"}
        )
        case_id = created["result"]["case"]["case_id"]
        omega.bind_services({"approval_identity_provider": ScopedProvider()})
        with pytest.raises(PermissionError, match="lacks required scope"):
            omega.execute_decision_subfunction(
                f"{OMEGA_DECISION_CENTER_ID}.070", {"case_id": case_id}
            )
        rejected = omega.execute_decision_subfunction(
            f"{OMEGA_DECISION_CENTER_ID}.071", {"case_id": case_id}
        )
        assert rejected["result"]["status"] == "rejected"
        assert rejected["result"]["approver_id"] == "reviewer-2"
        assert rejected["execution_authorized"] is False
    finally:
        kernel.close()


def test_approval_events_are_attributed_and_audit_chain_remains_valid(tmp_path):
    class VerifiedProvider:
        def verify_approval(self, payload):
            return {"verified": True, "approver_id": "audited-reviewer",
                    "scopes": ["omega:approval:approve"]}

    kernel = Kernel(tmp_path / "approval-audit.db")
    try:
        omega = OmegaControlPlane(kernel)
        omega.bind_services({"approval_identity_provider": VerifiedProvider()})
        created = omega.execute_decision_subfunction(
            f"{OMEGA_DECISION_CENTER_ID}.066", {"subject": "Audited approval"}
        )
        case_id = created["result"]["case"]["case_id"]
        approved = omega.execute_decision_subfunction(
            f"{OMEGA_DECISION_CENTER_ID}.070", {"case_id": case_id}
        )
        assert approved["result"]["status"] == "approved"

        audit = omega.kernel.list_audit(limit=20)
        approval_entries = [item for item in audit
                            if str(item["action"]).startswith("omega.approval.")]
        assert {item["action"] for item in approval_entries} >= {
            "omega.approval.created", "omega.approval.approve"
        }
        assert all(item["actor_id"] in {"omega", "audited-reviewer"}
                   for item in approval_entries)
        assert omega.audit_integrity()["ok"] is True
    finally:
        kernel.close()


def test_approval_store_rejects_non_json_and_non_object_payloads(tmp_path):
    import pytest
    from worldcore.omega_decision_function import OmegaApprovalStore

    store = OmegaApprovalStore(str(tmp_path / "approval-payload.db"))
    with pytest.raises((TypeError, ValueError)):
        store.create("Invalid payload", {"not_json": object()})
    with pytest.raises((TypeError, ValueError)):
        store.create("NaN payload", {"not_finite": float("nan")})



def test_runtime_cannot_approve_expired_case_even_with_valid_identity(tmp_path):
    from datetime import datetime, timedelta, timezone
    import pytest

    class VerifiedProvider:
        def verify_approval(self, payload):
            return {"verified": True, "approver_id": "reviewer-expiry",
                    "scopes": ["omega:approval:approve"]}

    kernel = Kernel(tmp_path / "approval-runtime-expiry.db")
    try:
        omega = OmegaControlPlane(kernel)
        created = omega.execute_decision_subfunction(
            f"{OMEGA_DECISION_CENTER_ID}.066",
            {"subject": "Expired release",
             "expires_at": (datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat()},
        )
        case_id = created["result"]["case"]["case_id"]
        omega.bind_services({"approval_identity_provider": VerifiedProvider()})
        with pytest.raises(ValueError, match="has expired"):
            omega.execute_decision_subfunction(
                f"{OMEGA_DECISION_CENTER_ID}.070", {"case_id": case_id}
            )
        expiry = omega.execute_decision_subfunction(
            f"{OMEGA_DECISION_CENTER_ID}.077", {"case_id": case_id}
        )
        assert expiry["result"]["expired"] is True
        assert expiry["result"]["case"]["state"] == "expired"
    finally:
        kernel.close()

def test_decision_center_reports_verified_dispatch_coverage(tmp_path):
    kernel = Kernel(tmp_path / "omega-decision-coverage.db")
    try:
        omega = OmegaControlPlane(kernel)
        coverage = omega.list_decision_function_capabilities()
        assert coverage["coverage_valid"] is True
        assert coverage["dispatch_ready"] == 100
        assert coverage["dispatch_unmapped"] == 0
        assert coverage["shared_analysis_routes"] == 85
        assert coverage["approval_gated"] == 13
        assert coverage["external_identity_provider_required"] == 9
        assert coverage["execution_authorized"] is False
        assert {item["execution_status"] for item in coverage["capabilities"]} >= {
            "native_engine", "shared_analysis", "approval_workflow",
            "identity_provider_required", "self_check",
        }
    finally:
        kernel.close()


def test_decision_center_rejects_invalid_subject_and_non_finite_option_cost(tmp_path):
    import pytest

    kernel = Kernel(tmp_path / "omega-decision-invalid-numbers.db")
    try:
        omega = OmegaControlPlane(kernel)
        with pytest.raises(ValueError, match="subject must be text"):
            omega.execute_decision_subfunction(
                f"{OMEGA_DECISION_CENTER_ID}.002", {"subject": None}
            )
        with pytest.raises(ValueError, match="option cost"):
            omega.execute_decision_subfunction(
                f"{OMEGA_DECISION_CENTER_ID}.050",
                {"subject": "Deployment", "options": [
                    {"option_id": "a", "cost": float("nan")},
                    {"option_id": "b", "cost": 2},
                ]},
            )
    finally:
        kernel.close()
