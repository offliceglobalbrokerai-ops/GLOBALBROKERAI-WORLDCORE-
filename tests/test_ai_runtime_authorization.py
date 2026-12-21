from fastapi.testclient import TestClient

from worldcore.ai.orchestrator import AIOrchestrator
from worldcore.ai.providers import ProviderResponse
from worldcore.app import create_app


class FakeProvider:
    name = "test-local"

    def generate(self, prompt: str, *, model: str, timeout: float = 60.0) -> ProviderResponse:
        return ProviderResponse(text=f"{model}:{prompt}", provider=self.name, model=model)


def _client(tmp_path):
    orchestrator = AIOrchestrator()
    orchestrator.register_provider(FakeProvider())
    app = create_app(tmp_path / "runtime.db", ai_orchestrator=orchestrator)
    client = TestClient(app)
    payload = {
        "email": "runtime-user@example.com",
        "display_name": "Runtime User",
        "password": "a-long-secure-password",
    }
    assert client.post("/auth/register", json=payload).status_code == 201
    login = client.post(
        "/auth/login",
        json={"email": payload["email"], "password": payload["password"]},
    )
    assert login.status_code == 200
    client.headers.update({"Authorization": f"Bearer {login.json()['access_token']}"})
    return app, client


def test_task_execution_requires_kernel_runtime_capability(tmp_path):
    app, client = _client(tmp_path)
    created = client.post(
        "/tasks",
        json={"prompt": "hello", "provider": "test-local", "model": "small"},
    )
    assert created.status_code == 201
    task_id = created.json()["task_id"]

    app.state.kernel.revoke_capability(
        app.state.ai_runtime_module_id, app.state.ai_runtime_capability
    )
    response = client.post(f"/tasks/{task_id}/run")
    assert response.status_code == 403
    assert client.get(f"/tasks/{task_id}").json()["status"] == "queued"
    events = client.get("/kernel/events").json()["events"]
    assert any(event["name"] == "kernel.capability.denied" for event in events)


def test_authorized_task_execution_uses_explicit_provider(tmp_path):
    _app, client = _client(tmp_path)
    created = client.post(
        "/tasks",
        json={"prompt": "hello", "provider": "test-local", "model": "small"},
    )
    assert created.status_code == 201
    response = client.post(f"/tasks/{created.json()['task_id']}/run")
    assert response.status_code == 200
    assert response.json()["status"] == "succeeded"
    assert response.json()["result"] == "small:hello"
