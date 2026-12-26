from worldcore.ai.orchestrator import AIOrchestrator
from worldcore.kernel import Kernel
from worldcore.omega import OmegaControlPlane
from worldcore.language_ecosystem_integration import LanguageEcosystemIntegration


def test_language_ecosystem_integrates_with_orchestrator_omega_and_kernel(tmp_path):
    kernel = Kernel(tmp_path / "language-integration.sqlite3")
    omega = OmegaControlPlane(kernel)
    orchestrator = AIOrchestrator()
    snapshot = LanguageEcosystemIntegration(orchestrator, omega, kernel).snapshot()

    assert snapshot["summary"]["language_groups"] == 6
    assert snapshot["integrations"]["ai_orchestrator"]["connected"] is True
    assert snapshot["integrations"]["ai_orchestrator"]["provider_count"] == 0
    assert snapshot["integrations"]["omega"]["connected"] is True
    assert snapshot["integrations"]["omega"]["registered_subfunctions"] == 100
    assert snapshot["integrations"]["kernel"]["connected"] is True
    assert snapshot["integrations"]["worldcore_ide"]["connected"] is True


def test_language_integration_reports_explicit_provider_registration(tmp_path):
    from dataclasses import dataclass
    from worldcore.ai.providers import ProviderResponse

    @dataclass
    class LocalProvider:
        name: str = "local-test"

        def generate(self, prompt, *, model, timeout=60.0):
            return ProviderResponse(prompt, self.name, model)

    kernel = Kernel(tmp_path / "language-provider.sqlite3")
    omega = OmegaControlPlane(kernel)
    orchestrator = AIOrchestrator()
    orchestrator.register_provider(LocalProvider())
    snapshot = LanguageEcosystemIntegration(orchestrator, omega, kernel).snapshot()

    assert snapshot["integrations"]["ai_orchestrator"]["providers"] == ["local-test"]
    assert (
        snapshot["integrations"]["ai_orchestrator"]["routing"]
        == "explicit_provider_selection_only"
    )


def test_language_integration_does_not_expose_absolute_paths_or_execution(tmp_path):
    kernel = Kernel(tmp_path / "language-safety.sqlite3")
    snapshot = LanguageEcosystemIntegration(
        AIOrchestrator(), OmegaControlPlane(kernel), kernel
    ).snapshot()

    assert snapshot["safety"]["executes_user_code"] is False
    assert snapshot["safety"]["installs_software"] is False
    assert all(
        "path" not in tool
        for item in snapshot["toolchains"]
        for tool in item["available"]
    )


def test_language_ecosystem_status_api_is_available_to_ide(tmp_path):
    from fastapi.testclient import TestClient
    from worldcore.app import create_app

    client = TestClient(create_app(database_path=tmp_path / "language-api.sqlite3"))
    response = client.get("/language-ecosystem/status")

    assert response.status_code == 200
    payload = response.json()
    assert payload["summary"]["language_groups"] == 6
    assert payload["integrations"]["ai_orchestrator"]["connected"] is True
    assert payload["integrations"]["omega"]["connected"] is True
    assert payload["integrations"]["worldcore_ide"]["connected"] is True
