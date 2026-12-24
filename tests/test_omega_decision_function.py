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


def test_decision_center_unimplemented_capabilities_fail_closed(tmp_path):
    kernel = Kernel(tmp_path / "omega-decision-gates.db")
    try:
        omega = OmegaControlPlane(kernel)
        result = omega.execute_decision_subfunction(
            f"{OMEGA_DECISION_CENTER_ID}.050", {}
        )
        assert result["status"] == "adapter_required"
        assert result["executed"] is False
        coverage = omega.list_decision_function_capabilities()
        assert coverage["total"] == 100
        assert coverage["implemented"] == 2
        assert coverage["adapter_required"] == 98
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
