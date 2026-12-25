from worldcore.kernel import Kernel
from worldcore.omega import OmegaControlPlane
from worldcore.omega_intelligence_function_registry import (
    OMEGA_INTELLIGENCE_CENTER_ID,
    OmegaIntelligenceFunctionRegistry,
)
from worldcore.omega_main_function_registry import OmegaMainFunctionRegistry


def test_omega_has_six_main_functions_and_exactly_600_linked_subfunctions():
    catalog = OmegaMainFunctionRegistry()
    report = catalog.validate()

    assert report["valid"] is True
    assert report["main_function_count"] == 6
    assert report["subfunction_count"] == 600
    assert report["linked_subfunction_count"] == 600
    assert len(catalog.list_main_functions()) == 6
    assert len(catalog.list_subfunctions()) == 600


def test_intelligence_center_has_100_stable_subfunction_ids():
    registry = OmegaIntelligenceFunctionRegistry()
    report = registry.validate()
    items = registry.list_subfunctions()

    assert report["valid"] is True
    assert report["subfunction_count"] == 100
    assert items[0]["function_id"] == f"{OMEGA_INTELLIGENCE_CENTER_ID}.001"
    assert items[-1]["function_id"] == f"{OMEGA_INTELLIGENCE_CENTER_ID}.100"
    assert all(item["parent_function_id"] == OMEGA_INTELLIGENCE_CENTER_ID for item in items)


def test_omega_evidence_registry_synchronizes_all_600_subfunctions(tmp_path):
    omega = OmegaControlPlane(Kernel(tmp_path / "omega-six.sqlite3"))
    evidence = omega.evidence_function_runtime.list_evidence(limit=1000)

    assert len(evidence) == 600
    assert omega.validate_all_function_links()["valid"] is True
    assert omega.validate_all_function_links()["main_function_count"] == 6
    assert omega.validate_all_function_links()["total_subfunction_count"] == 600


def test_intelligence_request_uses_native_handler_and_records_evidence(tmp_path):
    omega = OmegaControlPlane(Kernel(tmp_path / "omega-intelligence.sqlite3"))
    item = omega.intelligence_function_registry.list_subfunctions()[0]

    result = omega.execute_intelligence_subfunction(item["function_id"], {"question": "test"})

    assert result["status"] == "completed"
    assert result["executed"] is True
    assert result["execution_authorized"] is False
    assert result["mutation_applied"] is False
    activity = omega.evidence_function_runtime.list_activity(item["function_id"])
    assert activity[0]["operation"] == "intelligence_subfunction.request"
    assert activity[0]["outcome"] == "completed"
