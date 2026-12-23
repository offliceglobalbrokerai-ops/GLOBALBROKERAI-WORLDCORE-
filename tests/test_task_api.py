from dataclasses import dataclass

import pytest

from fastapi.testclient import TestClient

from worldcore.ai.orchestrator import AIOrchestrator
from worldcore.ai.providers import ProviderResponse
from worldcore.app import create_app


API_TOKEN = "test-administrator-token-with-more-than-32-characters"


@pytest.fixture(autouse=True)
def configure_task_api_authentication(monkeypatch):
    monkeypatch.setenv("WORLDCORE_API_TOKEN", API_TOKEN)
    monkeypatch.delenv("WORLDCORE_READ_TOKEN", raising=False)


def authorized_client(app):
    return TestClient(app, headers={"Authorization": f"Bearer {API_TOKEN}"})


@dataclass
class FakeProvider:
    name: str = "local-test"

    def generate(self, prompt: str, *, model: str, timeout: float = 60.0) -> ProviderResponse:
        return ProviderResponse(text=f"result:{prompt}", provider=self.name, model=model)


def test_task_api_creates_lists_and_reads_task(tmp_path) -> None:
    client = authorized_client(create_app(tmp_path / "api.sqlite3"))
    response = client.post(
        "/tasks", json={"prompt": "hello", "provider": "ollama", "model": "qwen"}
    )
    assert response.status_code == 201
    task = response.json()
    assert task["status"] == "queued"
    assert client.get("/tasks").json()["tasks"][0]["task_id"] == task["task_id"]
    detail = client.get(f"/tasks/{task['task_id']}").json()
    listed = client.get("/tasks").json()["tasks"][0]
    assert detail == task
    assert "claim_token" not in detail
    assert "claim_token" not in listed


def test_task_api_validates_payload_and_unknown_task(tmp_path) -> None:
    client = TestClient(create_app(tmp_path / "api.sqlite3"))
    assert client.post(
        "/tasks", json={"prompt": "", "provider": "ollama", "model": "qwen"}
    ).status_code == 422
    assert client.get("/tasks/not-a-real-id").status_code == 404


def test_task_execution_uses_explicit_fake_provider(tmp_path) -> None:
    orchestrator = AIOrchestrator()
    orchestrator.register_provider(FakeProvider())
    client = authorized_client(create_app(tmp_path / "api.sqlite3", orchestrator))
    created = client.post(
        "/tasks", json={"prompt": "hello", "provider": "local-test", "model": "fake-model"}
    ).json()
    response = client.post(f"/tasks/{created['task_id']}/run")
    assert response.status_code == 200
    assert response.json()["status"] == "succeeded"
    assert response.json()["result"] == "result:hello"
    assert client.post(f"/tasks/{created['task_id']}/run").status_code == 409


def test_unknown_provider_fails_without_fallback(tmp_path) -> None:
    client = authorized_client(create_app(tmp_path / "api.sqlite3", AIOrchestrator()))
    created = client.post(
        "/tasks", json={"prompt": "hello", "provider": "paid-cloud", "model": "model"}
    ).json()
    response = client.post(f"/tasks/{created['task_id']}/run")
    assert response.status_code == 502
    assert client.get(f"/tasks/{created['task_id']}").json()["status"] == "failed"


def test_pico_analytics_endpoint_returns_explainable_summary(tmp_path) -> None:
    client = authorized_client(create_app(tmp_path / "pico.sqlite3"))
    response = client.post(
        "/pico/analyze",
        json={"metric_id": "cpu.load", "source": "local-agent", "values": [1, 2, 3]},
    )
    assert response.status_code == 200
    assert response.json()["mean"] == 2.0
    assert response.json()["direction"] == "increasing"
    assert response.json()["source"] == "local-agent"


def test_pico_analytics_rejects_non_finite_values(tmp_path) -> None:
    client = TestClient(create_app(tmp_path / "pico.sqlite3"))
    response = client.post(
        "/pico/analyze",
        json={"metric_id": "cpu.load", "source": "local-agent", "values": [1, "NaN"]},
    )
    assert response.status_code == 422

def test_task_creation_does_not_expose_internal_claim_token(tmp_path):
    client = authorized_client(create_app(tmp_path / "task-create-token.sqlite3"))
    response = client.post(
        "/tasks", json={"prompt": "hello", "provider": "ollama", "model": "qwen"}
    )
    assert response.status_code == 201
    assert "claim_token" not in response.json()
