from dataclasses import dataclass

from fastapi.testclient import TestClient

from worldcore.ai.orchestrator import AIOrchestrator
from worldcore.ai.providers import ProviderResponse
from worldcore.app import create_app


@dataclass
class FakeProvider:
    name: str = "local-test"

    def generate(self, prompt: str, *, model: str, timeout: float = 60.0) -> ProviderResponse:
        return ProviderResponse(text=f"result:{prompt}", provider=self.name, model=model)


def _authenticated_client(app, email: str = "person@example.com") -> TestClient:
    client = TestClient(app)
    created = client.post(
        "/auth/register",
        json={
            "email": email,
            "display_name": "Test User",
            "password": "a-long-secure-password",
        },
    )
    assert created.status_code == 201
    login = client.post(
        "/auth/login",
        json={"email": email, "password": "a-long-secure-password"},
    )
    assert login.status_code == 200
    client.headers.update({"Authorization": f"Bearer {login.json()['access_token']}"})
    return client


def test_task_api_requires_account_session(tmp_path) -> None:
    client = TestClient(create_app(tmp_path / "api.sqlite3"))
    assert client.post(
        "/tasks", json={"prompt": "hello", "provider": "ollama", "model": "qwen"}
    ).status_code == 401
    assert client.get("/tasks").status_code == 401
    assert client.get("/tasks/not-a-real-id").status_code == 401


def test_task_api_creates_lists_and_reads_only_own_tasks(tmp_path) -> None:
    app = create_app(tmp_path / "api.sqlite3")
    owner = _authenticated_client(app)
    other = _authenticated_client(app, "other@example.com")
    response = owner.post(
        "/tasks", json={"prompt": "hello", "provider": "ollama", "model": "qwen"}
    )
    assert response.status_code == 201
    task = response.json()
    assert task["status"] == "queued"
    assert owner.get("/tasks").json()["tasks"][0]["task_id"] == task["task_id"]
    assert owner.get(f"/tasks/{task['task_id']}").json() == task
    assert other.get(f"/tasks/{task['task_id']}").status_code == 404
    assert other.get("/tasks").json()["tasks"] == []


def test_task_api_validates_payload_and_unknown_task(tmp_path) -> None:
    client = _authenticated_client(create_app(tmp_path / "api.sqlite3"))
    assert client.post(
        "/tasks", json={"prompt": "", "provider": "ollama", "model": "qwen"}
    ).status_code == 422
    assert client.get("/tasks/not-a-real-id").status_code == 404


def test_task_execution_uses_explicit_fake_provider(tmp_path) -> None:
    orchestrator = AIOrchestrator()
    orchestrator.register_provider(FakeProvider())
    client = _authenticated_client(create_app(tmp_path / "api.sqlite3", orchestrator))
    created = client.post(
        "/tasks", json={"prompt": "hello", "provider": "local-test", "model": "fake-model"}
    ).json()
    response = client.post(f"/tasks/{created['task_id']}/run")
    assert response.status_code == 200
    assert response.json()["status"] == "succeeded"
    assert response.json()["result"] == "result:hello"
    assert client.post(f"/tasks/{created['task_id']}/run").status_code == 409


def test_unknown_provider_fails_without_fallback(tmp_path) -> None:
    client = _authenticated_client(create_app(tmp_path / "api.sqlite3", AIOrchestrator()))
    created_response = client.post(
        "/tasks", json={"prompt": "hello", "provider": "paid-cloud", "model": "model"}
    )
    assert created_response.status_code == 201
    created = created_response.json()
    response = client.post(f"/tasks/{created['task_id']}/run")
    assert response.status_code == 502
    assert client.get(f"/tasks/{created['task_id']}").json()["status"] == "failed"


def test_pico_analytics_endpoint_returns_explainable_summary(tmp_path) -> None:
    client = TestClient(create_app(tmp_path / "pico.sqlite3"))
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
