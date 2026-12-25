from worldcore.kernel import Kernel
from worldcore.omega import OmegaControlPlane
from worldcore.omega_intelligence_function_registry import (
    OMEGA_INTELLIGENCE_CENTER_ID,
    OmegaIntelligenceFunctionRegistry,
)
from worldcore.omega_main_function_registry import OmegaMainFunctionRegistry
from worldcore.omega_predictive_function_registry import OMEGA_PREDICTIVE_CENTER_ID, OmegaPredictiveFunctionRegistry
from worldcore.omega_integration_function_registry import (
    OMEGA_INTEGRATION_CENTER_ID,
    OmegaIntegrationFunctionRegistry,
)


def test_omega_has_ten_main_functions_and_exactly_1000_linked_subfunctions():
    catalog = OmegaMainFunctionRegistry()
    report = catalog.validate()

    assert report["valid"] is True
    assert report["main_function_count"] == 10
    assert report["subfunction_count"] == 1000
    assert report["linked_subfunction_count"] == 1000
    assert len(catalog.list_main_functions()) == 10
    assert len(catalog.list_subfunctions()) == 1000


def test_intelligence_center_has_100_stable_subfunction_ids():
    registry = OmegaIntelligenceFunctionRegistry()
    report = registry.validate()
    items = registry.list_subfunctions()

    assert report["valid"] is True
    assert report["subfunction_count"] == 100
    assert items[0]["function_id"] == f"{OMEGA_INTELLIGENCE_CENTER_ID}.001"
    assert items[-1]["function_id"] == f"{OMEGA_INTELLIGENCE_CENTER_ID}.100"
    assert all(item["parent_function_id"] == OMEGA_INTELLIGENCE_CENTER_ID for item in items)


def test_omega_evidence_registry_synchronizes_all_1000_subfunctions(tmp_path):
    omega = OmegaControlPlane(Kernel(tmp_path / "omega-ten.sqlite3"))
    evidence = omega.evidence_function_runtime.list_evidence(limit=1000)

    assert len(evidence) == 1000
    assert omega.validate_all_function_links()["valid"] is True
    assert omega.validate_all_function_links()["main_function_count"] == 10
    assert omega.validate_all_function_links()["total_subfunction_count"] == 1000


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


def test_workforce_center_has_100_stable_subfunction_ids():
    from worldcore.omega_workforce_function_registry import (
        OMEGA_WORKFORCE_CENTER_ID,
        OmegaWorkforceFunctionRegistry,
    )

    registry = OmegaWorkforceFunctionRegistry()
    items = registry.list_subfunctions()

    assert registry.validate()["valid"] is True
    assert len(items) == 100
    assert items[0]["function_id"] == f"{OMEGA_WORKFORCE_CENTER_ID}.001"
    assert items[-1]["function_id"] == f"{OMEGA_WORKFORCE_CENTER_ID}.100"
    assert all(item["parent_function_id"] == OMEGA_WORKFORCE_CENTER_ID for item in items)


def test_workforce_request_is_read_only_and_records_evidence(tmp_path):
    omega = OmegaControlPlane(Kernel(tmp_path / "omega-workforce.sqlite3"))
    item = omega.workforce_function_registry.list_subfunctions()[0]

    result = omega.execute_workforce_subfunction(item["function_id"])

    assert result["status"] == "completed"
    assert result["executed"] is True
    assert result["execution_authorized"] is False
    assert result["mutation_applied"] is False
    activity = omega.evidence_function_runtime.list_activity(item["function_id"])
    assert activity[0]["operation"] == "workforce_subfunction.request"
    assert activity[0]["outcome"] == "completed"



def test_integration_catalog_exposes_local_contract_runtime(tmp_path):
    omega = OmegaControlPlane(Kernel(tmp_path / "omega-integration.sqlite3"))
    catalog = omega.list_integration_functions()

    assert catalog["validation"]["valid"] is True
    assert len(catalog["subfunctions"]) == 100
    assert catalog["runtime_status"] == "native_local_contract_runtime"
    assert catalog["runtime_connected"] is True
    assert catalog["external_transport_available"] is True
    assert isinstance(catalog["external_transport_enabled"], bool)


def test_integration_center_has_100_unique_registered_subfunctions():
    registry = OmegaIntegrationFunctionRegistry()
    items = registry.list_subfunctions()

    assert registry.validate()["valid"] is True
    assert len(items) == 100
    assert items[0]["function_id"] == f"{OMEGA_INTEGRATION_CENTER_ID}.001"
    assert items[-1]["function_id"] == f"{OMEGA_INTEGRATION_CENTER_ID}.100"
    assert all(item["parent_function_id"] == OMEGA_INTEGRATION_CENTER_ID for item in items)
    assert len({item["name"] for item in items}) == 100


def test_predictive_center_has_100_distinct_registered_subfunctions():
    registry = OmegaPredictiveFunctionRegistry()
    items = registry.list_subfunctions()
    assert registry.validate()["valid"] is True
    assert len(items) == 100
    assert items[0]["function_id"] == f"{OMEGA_PREDICTIVE_CENTER_ID}.001"
    assert items[-1]["function_id"] == f"{OMEGA_PREDICTIVE_CENTER_ID}.100"
    assert len({item["name"] for item in items}) == 100
    assert all(item["parent_function_id"] == OMEGA_PREDICTIVE_CENTER_ID for item in items)


def test_omega_exposes_one_control_root_and_ten_real_main_functions():
    catalog = OmegaMainFunctionRegistry()

    roots = catalog.list_root_functions()
    functions = catalog.list_main_functions()

    assert len(roots) == 1
    assert roots[0]["kind"] == "control_root"
    assert roots[0]["main_function_count"] == 10
    assert len(functions) == 10
    assert all(item["kind"] == "main_function" for item in functions)
    assert all(item["subfunction_count"] == 100 for item in functions)
    assert len({item["function_id"] for item in functions}) == 10


def test_integration_subfunction_runs_local_contract_validation_and_records_evidence(tmp_path):
    omega = OmegaControlPlane(Kernel(tmp_path / "omega-integration-runtime.sqlite3"))
    item = omega.integration_function_registry.list_subfunctions()[0]

    result = omega.execute_integration_subfunction(
        item["function_id"],
        {"contract": {"contract_id": "internal-api", "owner": "worldcore"}},
    )

    assert result["status"] == "completed"
    assert result["executed"] is True
    assert result["execution_authorized"] is False
    assert result["mutation_applied"] is False
    assert result["result"]["connector_invoked"] is False
    assert result["result"]["external_data_transmitted"] is False
    activity = omega.evidence_function_runtime.list_activity(item["function_id"])
    assert activity[0]["operation"] == "integration_subfunction.request"
    assert activity[0]["outcome"] == "completed"


def test_unified_omega_dispatcher_routes_registered_subfunctions(tmp_path):
    omega = OmegaControlPlane(Kernel(tmp_path / "omega-unified-dispatch.sqlite3"))
    item = omega.integration_function_registry.list_subfunctions()[0]

    result = omega.execute_main_function_subfunction(
        item["function_id"],
        {"contract": {"contract_id": "dispatch-test"}},
    )

    assert result["function_id"] == item["function_id"]
    assert result["status"] == "completed"
    assert result["result"]["connector_invoked"] is False
    assert result["result"]["external_data_transmitted"] is False


def test_control_plane_api_exposes_ten_main_functions_under_one_root(tmp_path):
    omega = OmegaControlPlane(Kernel(tmp_path / "omega-main-function-api.sqlite3"))

    catalog = omega.list_main_functions()

    assert catalog["root_function_count"] == 1
    assert catalog["main_function_count"] == 10
    assert len(catalog["main_functions"]) == 10
    assert catalog["root_function"]["kind"] == "control_root"
    assert all(item["kind"] == "main_function" for item in catalog["main_functions"])
    assert catalog["total_subfunction_count"] == 1000


def test_omega_runs_bounded_cross_function_chain_and_reports_failures(tmp_path):
    omega = OmegaControlPlane(Kernel(tmp_path / "omega-function-chain.sqlite3"))
    item = omega.integration_function_registry.list_subfunctions()[0]

    result = omega.execute_main_function_chain(
        [
            {
                "function_id": item["function_id"],
                "payload": {"contract": {"contract_id": "chain-test"}},
            },
            {"function_id": "unknown.omega.function.001", "payload": {}},
        ],
        stop_on_error=False,
    )

    assert result["status"] == "partial"
    assert result["requested_count"] == 2
    assert result["processed_count"] == 2
    assert result["completed_count"] == 1
    assert result["failed_count"] == 1
    assert result["results"][0]["result"]["result"]["connector_invoked"] is False
    assert result["results"][1]["error_type"] == "KeyError"
    assert result["production_autonomy_enabled"] is False
