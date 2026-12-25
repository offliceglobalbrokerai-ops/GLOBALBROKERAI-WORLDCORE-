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


def account_client(app, email: str = "person@example.com") -> TestClient:
    client = TestClient(app)
    created = client.post("/auth/register", json={
        "email": email, "display_name": "Test User",
        "password": "a-long-secure-password",
    })
    assert created.status_code == 201
    login = client.post("/auth/login", json={
        "email": email, "password": "a-long-secure-password",
    })
    assert login.status_code == 200
    return client


def test_task_api_requires_account_and_scopes_tasks_to_owner(tmp_path) -> None:
    app = create_app(tmp_path / "api.sqlite3")
    anonymous = TestClient(app)
    payload = {"prompt": "hello", "provider": "ollama", "model": "qwen"}
    assert anonymous.post("/tasks", json=payload).status_code == 401
    assert anonymous.get("/tasks").status_code == 401

    first = account_client(app, "first@example.com")
    second = account_client(app, "second@example.com")
    response = first.post("/tasks", json=payload)
    assert response.status_code == 201
    task = response.json()
    assert task["status"] == "queued"
    assert first.get("/tasks").json()["tasks"][0]["task_id"] == task["task_id"]
    assert first.get(f"/tasks/{task['task_id']}").json() == task
    assert second.get("/tasks").json()["tasks"] == []
    assert second.get(f"/tasks/{task['task_id']}").status_code == 404
    assert second.post(f"/tasks/{task['task_id']}/run").status_code == 404


def test_task_api_validates_payload_and_unknown_task(tmp_path) -> None:
    client = account_client(create_app(tmp_path / "api.sqlite3"))
    assert client.post(
        "/tasks", json={"prompt": "", "provider": "ollama", "model": "qwen"}
    ).status_code == 422
    assert client.get("/tasks/not-a-real-id").status_code == 404


def test_task_execution_uses_explicit_fake_provider(tmp_path) -> None:
    orchestrator = AIOrchestrator()
    orchestrator.register_provider(FakeProvider())
    client = account_client(create_app(tmp_path / "api.sqlite3", orchestrator))
    created = client.post(
        "/tasks", json={"prompt": "hello", "provider": "local-test", "model": "fake-model"}
    ).json()
    response = client.post(f"/tasks/{created['task_id']}/run")
    assert response.status_code == 200
    assert response.json()["status"] == "succeeded"
    assert response.json()["result"] == "result:hello"
    history = client.get(f"/tasks/{created['task_id']}/runs")
    assert history.status_code == 200
    assert len(history.json()["runs"]) == 1
    assert history.json()["runs"][0]["status"] == "succeeded"
    assert history.json()["runs"][0]["result"] == "result:hello"
    assert client.post(f"/tasks/{created['task_id']}/run").status_code == 409


def test_unknown_provider_fails_without_fallback(tmp_path) -> None:
    client = account_client(create_app(tmp_path / "api.sqlite3"))
    created = client.post(
        "/tasks", json={"prompt": "hello", "provider": "paid-cloud", "model": "model"}
    ).json()
    response = client.post(f"/tasks/{created['task_id']}/run")
    assert response.status_code == 502
    assert client.get(f"/tasks/{created['task_id']}").json()["status"] == "failed"
    failed_runs = client.get(f"/tasks/{created['task_id']}/runs").json()["runs"]
    assert len(failed_runs) == 1
    assert failed_runs[0]["status"] == "failed"
    assert failed_runs[0]["error"] == "NoProviderConfigured"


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

def test_task_account_session_works_when_operator_api_token_is_configured(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("WORLDCORE_API_TOKEN", "operator-secret-that-is-long-enough-123456")
    client = account_client(create_app(tmp_path / "api-token.sqlite3"))
    response = client.post(
        "/tasks", json={"prompt": "private", "provider": "ollama", "model": "qwen"}
    )
    assert response.status_code == 201
    assert client.get("/tasks").status_code == 200



def test_task_run_history_is_not_visible_to_another_account(tmp_path):
    app = create_app(tmp_path / "run-history-isolation.sqlite3")
    first = account_client(app)
    created = first.post(
        "/tasks", json={"prompt": "private", "provider": "ollama", "model": "qwen"}
    ).json()
    assert first.get(f"/tasks/{created['task_id']}/runs").status_code == 200

    second = account_client(app)
    assert second.get(f"/tasks/{created['task_id']}/runs").status_code == 404


def test_task_api_persists_optional_subfunction_selection(tmp_path):
    client = account_client(create_app(tmp_path / "subfunction-api.sqlite3"))
    created = client.post(
        "/tasks",
        json={
            "prompt": "hello",
            "provider": "ollama",
            "model": "qwen",
            "subfunction_id": "ORC-0003",
        },
    )
    assert created.status_code == 201
    task = created.json()
    assert task["subfunction_id"] == "ORC-0003"
    assert client.get(f"/tasks/{task['task_id']}").json()["subfunction_id"] == "ORC-0003"


def test_task_api_rejects_malformed_subfunction_identifier(tmp_path):
    client = account_client(create_app(tmp_path / "bad-subfunction-api.sqlite3"))
    response = client.post(
        "/tasks",
        json={
            "prompt": "hello",
            "provider": "ollama",
            "model": "qwen",
            "subfunction_id": "EXEC-SHELL",
        },
    )
    assert response.status_code == 422
