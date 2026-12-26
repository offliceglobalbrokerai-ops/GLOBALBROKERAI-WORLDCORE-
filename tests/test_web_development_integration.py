from __future__ import annotations

from fastapi.testclient import TestClient

from worldcore.app import create_app


def test_web_development_engine_is_bound_to_platform_services(tmp_path):
    application = create_app(
        database_path=tmp_path / "web-development-integration.sqlite3"
    )
    client = TestClient(application)

    response = client.get("/web-development/catalogue")

    assert response.status_code == 200
    payload = response.json()
    integrations = payload["integrations"]
    assert integrations["ai_orchestrator"]["connected"] is True
    assert integrations["ai_orchestrator"]["routing"] == "explicit_provider_selection_only"
    assert integrations["omega"]["connected"] is True
    assert integrations["omega"]["authority"] == "OMEGA_supervises; kernel_enforces"
    assert integrations["kernel"]["connected"] is True
    assert integrations["kernel"]["execution_policy"] == "catalogue_and_toolchain_discovery_only"
    assert integrations["worldcore_ide"]["connected"] is False
    assert integrations["worldcore_ide"]["surface_available"] is True
    assert integrations["worldcore_ide"]["connection_mode"] == "consumer_endpoint"
    assert application.state.omega._services["web_development"] is application.state.web_development
    assert payload["safety"]["executes_user_code"] is False
    assert payload["safety"]["kernel_execution_capability_granted"] is False
    assert payload["safety"]["external_dispatch_enabled"] is False


def test_web_development_catalogue_rejects_mutating_http_methods(tmp_path):
    client = TestClient(
        create_app(database_path=tmp_path / "web-development-read-only.sqlite3")
    )

    response = client.post("/web-development/catalogue", json={"execute": True})

    assert response.status_code == 405
