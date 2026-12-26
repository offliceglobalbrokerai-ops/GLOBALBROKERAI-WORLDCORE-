from __future__ import annotations

from fastapi.testclient import TestClient

from worldcore.app import create_app


def _client(tmp_path, monkeypatch):
    monkeypatch.delenv("WORLDCORE_API_TOKEN", raising=False)
    monkeypatch.delenv("WORLDCORE_READ_TOKEN", raising=False)
    application = create_app(database_path=tmp_path / "platform-contracts.sqlite3")
    return application, TestClient(application)


def test_platform_services_are_bound_to_omega_and_api(tmp_path, monkeypatch):
    application, client = _client(tmp_path, monkeypatch)

    services = application.state.omega._services
    assert services["language_ecosystem"] is application.state.language_ecosystem
    assert services["web_development"] is application.state.web_development
    assert services["ai_orchestrator"] is application.state.ai_orchestrator
    assert services["kernel"] is application.state.kernel

    language = client.get("/language-ecosystem/status")
    web = client.get("/web-development/catalogue")

    assert language.status_code == 200
    assert web.status_code == 200
    assert language.json()["integrations"]["omega"]["connected"] is True
    assert web.json()["integrations"]["omega"]["connected"] is True


def test_platform_catalogues_report_truthful_ide_connection_states(
    tmp_path, monkeypatch
):
    _, client = _client(tmp_path, monkeypatch)

    language = client.get("/language-ecosystem/status").json()
    web = client.get("/web-development/catalogue").json()

    assert language["integrations"]["worldcore_ide"]["connected"] is True
    assert web["integrations"]["worldcore_ide"]["connected"] is False
    assert web["integrations"]["worldcore_ide"]["surface_available"] is True
    assert web["integrations"]["worldcore_ide"]["connection_mode"] == "consumer_endpoint"


def test_platform_development_catalogues_are_read_only(tmp_path, monkeypatch):
    _, client = _client(tmp_path, monkeypatch)

    for path in ("/language-ecosystem/status", "/web-development/catalogue"):
        response = client.post(path, json={"execute": True})
        assert response.status_code == 405


def test_platform_development_services_never_execute_or_install_code(
    tmp_path, monkeypatch
):
    _, client = _client(tmp_path, monkeypatch)

    language = client.get("/language-ecosystem/status").json()
    web = client.get("/web-development/catalogue").json()

    assert language["safety"]["installs_software"] is False
    assert language["safety"]["executes_compilers"] is False
    assert language["safety"]["executes_user_code"] is False
    assert web["safety"]["installs_packages"] is False
    assert web["safety"]["downloads_runtimes"] is False
    assert web["safety"]["executes_compilers"] is False
    assert web["safety"]["executes_user_code"] is False
    assert web["safety"]["starts_database_services"] is False
