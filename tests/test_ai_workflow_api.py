from fastapi.testclient import TestClient

from worldcore.ai.orchestrator import AIOrchestrator
from worldcore.ai.providers import ProviderResponse
from worldcore.app import create_app


class FakeProvider:
    name = "test-local"

    def generate(self, prompt: str, *, model: str, timeout: float = 60.0) -> ProviderResponse:
        assert "workflow_input" in prompt
        return ProviderResponse("AI workflow result", self.name, model)


def _client(tmp_path):
    orchestrator = AIOrchestrator()
    orchestrator.register_provider(FakeProvider())
    app = create_app(tmp_path / "workflow-api.db", orchestrator)
    client = TestClient(app)
    credentials = {
        "email": "workflow-owner@example.com",
        "display_name": "Workflow Owner",
        "password": "a-long-secure-password",
    }
    assert client.post("/auth/register", json=credentials).status_code == 201
    login = client.post(
        "/auth/login",
        json={"email": credentials["email"], "password": credentials["password"]},
    )
    assert login.status_code == 200
    client.headers.update({"Authorization": f"Bearer {login.json()['access_token']}"})
    user_id = login.json()["user"]["user_id"]
    organization = client.post("/organizations", json={"name": "AI Test Organization"})
    assert organization.status_code == 201
    organization_id = organization.json()["organization_id"]
    grant = client.post(
        f"/organizations/{organization_id}/workflow-capability-grants",
        json={"principal_ref": user_id, "capability": "ai.generate"},
    )
    assert grant.status_code == 201
    definition = client.post(
        f"/organizations/{organization_id}/workflows",
        json={
            "name": "AI analysis",
            "steps": [{
                "key": "analyze",
                "title": "Analyze record",
                "required_capability": "ai.generate",
                "approval_required": False,
                "max_attempts": 2,
            }],
        },
    )
    assert definition.status_code == 201
    run = client.post(
        f"/organizations/{organization_id}/workflows/{definition.json()['workflow_id']}/runs",
        json={"idempotency_key": "workflow-run-1", "input_data": {"record_ref": "R-1"}},
    )
    assert run.status_code == 201
    return client, organization_id, run.json()["run_id"]


def test_ai_workflow_step_runs_through_authenticated_capability_gate(tmp_path):
    client, organization_id, run_id = _client(tmp_path)
    response = client.post(
        f"/organizations/{organization_id}/workflow-runs/{run_id}/steps/analyze/run-ai",
        json={"provider": "test-local", "model": "small"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "succeeded"
    assert body["steps"][0]["result"]["text"] == "AI workflow result"


def test_ai_workflow_step_rejects_unregistered_provider(tmp_path):
    client, organization_id, run_id = _client(tmp_path)
    response = client.post(
        f"/organizations/{organization_id}/workflow-runs/{run_id}/steps/analyze/run-ai",
        json={"provider": "unregistered", "model": "small"},
    )
    assert response.status_code == 422
    current = client.get(
        f"/organizations/{organization_id}/workflow-runs/{run_id}"
    ).json()
    assert current["steps"][0]["status"] == "queued"


def test_ai_workflow_step_requires_account_session(tmp_path):
    app = create_app(tmp_path / "workflow-api.db")
    client = TestClient(app)
    response = client.post(
        "/organizations/org/run-1/steps/analyze/run-ai",
        json={"provider": "ollama", "model": "small"},
    )
    assert response.status_code == 401
