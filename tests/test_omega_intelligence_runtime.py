from worldcore.kernel import Kernel
from worldcore.omega import OmegaControlPlane
from worldcore.omega_intelligence_function_registry import OMEGA_INTELLIGENCE_CENTER_ID


def test_all_100_intelligence_capabilities_have_working_native_handlers(tmp_path):
    omega = OmegaControlPlane(Kernel(tmp_path / "omega-intelligence.sqlite3"))
    capabilities = omega.list_intelligence_functions()["capabilities"]

    assert capabilities["total"] == 100
    assert capabilities["implemented"] == 100
    assert capabilities["adapter_required"] == 0
    assert all(item["execution_status"] == "native_local_handler"
               for item in omega.intelligence_function_registry.list_subfunctions())

    results = []
    for item in omega.intelligence_function_registry.list_subfunctions():
        result = omega.execute_intelligence_subfunction(item["function_id"], {})
        results.append(result)
        assert result["status"] == "completed"
        assert result["executed"] is True
        assert result["execution_authorized"] is False
        assert result["mutation_applied"] is False
        assert result["parent_function_id"] == OMEGA_INTELLIGENCE_CENTER_ID
        assert isinstance(result["result"], dict)

    assert len(results) == 100
    for item in omega.intelligence_function_registry.list_subfunctions():
        activity = omega.evidence_function_runtime.list_activity(item["function_id"], limit=1)
        assert activity
        assert activity[0]["operation"] == "intelligence_subfunction.request"
        assert activity[0]["outcome"] == "completed"


def test_intelligence_knowledge_handler_searches_local_context(tmp_path):
    omega = OmegaControlPlane(Kernel(tmp_path / "omega-knowledge.sqlite3"))
    omega.record_decision("architecture:omega", "six-function control plane", actor="test")

    function_id = f"{OMEGA_INTELLIGENCE_CENTER_ID}.011"
    result = omega.execute_intelligence_subfunction(
        function_id, {"query": "six-function"}
    )

    assert result["status"] == "completed"
    assert result["result"]["knowledge_count"] == 1
    assert result["result"]["external_sources_checked"] is False


def test_intelligence_rejects_unknown_capability_and_invalid_payload(tmp_path):
    omega = OmegaControlPlane(Kernel(tmp_path / "omega-validation.sqlite3"))

    try:
        omega.execute_intelligence_subfunction("omega.intelligence_evolution_center.101", {})
    except KeyError:
        pass
    else:
        raise AssertionError("unknown capability must be rejected")

    try:
        omega.execute_intelligence_subfunction(
            f"{OMEGA_INTELLIGENCE_CENTER_ID}.001", []
        )
    except TypeError:
        pass
    else:
        raise AssertionError("non-object payload must be rejected")
