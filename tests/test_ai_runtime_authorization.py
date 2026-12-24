from datetime import datetime, timedelta, timezone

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
    return app, TestClient(app)


def _mission(client):
    response = client.post("/omniogen/missions", json={
        "module_id": "worldcore.ai-runtime",
        "purpose": "Execute a bounded test task",
        "capabilities": ["ai.execute"],
        "expires_at": (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat(),
        "max_steps": 5,
    })
    assert response.status_code == 201
    return response.json()["mission_id"]


def test_task_execution_requires_kernel_runtime_capability(tmp_path):
    app, client = _client(tmp_path)
    mission_id = _mission(client)
    created = client.post(
        "/tasks",
        json={"prompt": "hello", "provider": "test-local", "model": "small", "mission_contract_id": mission_id},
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
    mission_id = _mission(client)
    created = client.post(
        "/tasks",
        json={"prompt": "hello", "provider": "test-local", "model": "small", "mission_contract_id": mission_id},
    )
    assert created.status_code == 201
    response = client.post(f"/tasks/{created.json()['task_id']}/run")
    assert response.status_code == 200
    assert response.json()["status"] == "succeeded"
    assert response.json()["result"] == "small:hello"
