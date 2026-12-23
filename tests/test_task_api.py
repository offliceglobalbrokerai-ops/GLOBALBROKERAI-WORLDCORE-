import pytest
from dataclasses import dataclass

from fastapi.testclient import TestClient

from worldcore.ai.orchestrator import AIOrchestrator
from worldcore.ai.providers import ProviderResponse
from worldcore.app import create_app


def authenticated_client(client):
    client.post("/auth/register", json={
        "email": "task-user@example.com", "display_name": "Task User",
        "password": "a-long-secure-password",
    })
    login = client.post("/auth/login", json={
        "email": "task-user@example.com", "password": "a-long-secure-password",
    })
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


@dataclass
class FakeProvider:
    name: str = "local-test"

    def generate(self, prompt: str, *, model: str, timeout: float = 60.0) -> ProviderResponse:
        return ProviderResponse(text=f"result:{prompt}", provider=self.name, model=model)


def test_task_api_creates_lists_and_reads_task(tmp_path) -> None:
    client = TestClient(create_app(tmp_path / "api.sqlite3"))
    headers = authenticated_client(client)
    response = client.post(
        "/tasks", headers=headers,
        json={"prompt": "hello", "provider": "ollama", "model": "qwen"}
    )
    assert response.status_code == 201
    task = response.json()
    assert task["status"] == "queued"
    assert client.get("/tasks", headers=headers).json()["tasks"][0]["task_id"] == task["task_id"]
    assert client.get(f"/tasks/{task['task_id']}", headers=headers).json() == task


def test_task_api_validates_payload_and_unknown_task(tmp_path) -> None:
    client = TestClient(create_app(tmp_path / "api.sqlite3"))
    headers = authenticated_client(client)
    assert client.post(
        "/tasks", headers=headers,
        json={"prompt": "", "provider": "ollama", "model": "qwen"}
    ).status_code == 422
    assert client.get("/tasks/not-a-real-id", headers=headers).status_code == 404
    assert client.get("/tasks/not-a-real-id").status_code == 401


def test_task_execution_uses_explicit_fake_provider(tmp_path) -> None:
    orchestrator = AIOrchestrator()
    orchestrator.register_provider(FakeProvider())
    client = TestClient(create_app(tmp_path / "api.sqlite3", orchestrator))
    headers = authenticated_client(client)
    created = client.post(
        "/tasks", headers=headers,
        json={"prompt": "hello", "provider": "local-test", "model": "fake-model"}
    ).json()
    response = client.post(f"/tasks/{created['task_id']}/run", headers=headers)
    assert response.status_code == 200
    assert response.json()["status"] == "succeeded"
    assert response.json()["result"] == "result:hello"
    assert client.post(f"/tasks/{created['task_id']}/run", headers=headers).status_code == 409


def test_unknown_provider_fails_without_fallback(tmp_path) -> None:
    client = TestClient(create_app(tmp_path / "api.sqlite3", AIOrchestrator()))
    headers = authenticated_client(client)
    created = client.post(
        "/tasks", headers=headers,
        json={"prompt": "hello", "provider": "paid-cloud", "model": "model"}
    ).json()
    response = client.post(f"/tasks/{created['task_id']}/run", headers=headers)
    assert response.status_code == 502
    assert client.get(f"/tasks/{created['task_id']}", headers=headers).json()["status"] == "failed"


def test_pico_analytics_endpoint_returns_explainable_summary(tmp_path) -> None:
    client = TestClient(create_app(tmp_path / "pico.sqlite3"))
    headers = authenticated_client(client)
    response = client.post(
        "/pico/analyze",
        headers=headers,
        json={"metric_id": "cpu.load", "source": "local-agent", "values": [1, 2, 3]},
    )
    assert response.status_code == 200
    assert response.json()["mean"] == 2.0
    assert response.json()["direction"] == "increasing"
    assert response.json()["source"] == "local-agent"


def test_pico_analytics_rejects_non_finite_values(tmp_path) -> None:
    client = TestClient(create_app(tmp_path / "pico.sqlite3"))
    headers = authenticated_client(client)
    response = client.post(
        "/pico/analyze",
        headers=headers,
        json={"metric_id": "cpu.load", "source": "local-agent", "values": [1, "NaN"]},
    )
    assert response.status_code == 422


def test_personal_tasks_are_isolated_between_accounts(tmp_path):
    client = TestClient(create_app(tmp_path / "task-isolation.sqlite3"))
    first_headers = authenticated_client(client)
    first = client.post("/tasks", headers=first_headers, json={
        "prompt": "private task", "provider": "ollama", "model": "qwen",
    }).json()

    client.post("/auth/register", json={
        "email": "other-task-user@example.com", "display_name": "Other",
        "password": "another-long-secure-password",
    })
    second_login = client.post("/auth/login", json={
        "email": "other-task-user@example.com", "password": "another-long-secure-password",
    })
    second_headers = {
        "Authorization": f"Bearer {second_login.json()['access_token']}"
    }
    assert client.get(f"/tasks/{first['task_id']}", headers=second_headers).status_code == 404
    assert client.post(
        f"/tasks/{first['task_id']}/run", headers=second_headers
    ).status_code == 404
    assert client.get("/tasks", headers=second_headers).json()["tasks"] == []



def test_omega_api_requires_platform_operator_and_exposes_worker_controls(
    tmp_path, monkeypatch
):
    orchestrator = AIOrchestrator()
    client = TestClient(create_app(tmp_path / "omega-api.sqlite3", orchestrator))
    try:
        assert client.get("/omega/status").status_code == 401
        headers = authenticated_client(client)
        token = headers["Authorization"].split(" ", 1)[1]
        user = client.app.state.auth_service.authenticate(token)
        assert user is not None
        assert client.get("/omega/status", headers=headers).status_code == 403
        assert client.post("/omega/workers/start", headers=headers).status_code == 403

        monkeypatch.setenv("WORLDCORE_OMEGA_ADMINS", str(user["user_id"]))
        initial = client.get("/omega/status", headers=headers)
        assert initial.status_code == 200
        assert initial.json()["authority"] == "OMEGA"
        assert initial.json()["status"] == "ready"
        assert initial.json()["capacity_policy"]["max_running_per_scope"] == 2
        assert initial.json()["reliability_policy"]["max_attempts"] == 3
        assert initial.json()["reliability_policy"]["lease_heartbeat"] == "enabled"
        assert initial.json()["reliability_policy"]["cancellation"] == "cooperative"
        assert initial.json()["reliability_policy"]["dead_letter_store"] == "sqlite"

        started = client.post("/omega/workers/start", headers=headers)
        assert started.status_code == 200
        assert started.json()["status"] == "running"
        assert client.post("/omega/workers/start", headers=headers).status_code == 409

        stopped = client.post("/omega/workers/stop", headers=headers)
        assert stopped.status_code == 200
        assert stopped.json()["shutdown_complete"] is True
        assert stopped.json()["status"] == "stopped"
        audit = client.app.state.kernel.list_audit()
        assert any(
            item["action"] == "omega.workers.start_requested"
            and item["actor_id"] == str(user["user_id"])
            for item in audit
        )
        assert any(
            item["action"] == "omega.workers.stop_completed"
            and item["actor_id"] == str(user["user_id"])
            for item in audit
        )
    finally:
        orchestrator.shutdown()


def test_app_shutdown_stops_omega_before_owned_runtime_closes(tmp_path, monkeypatch):
    application = create_app(tmp_path / "omega-shutdown.sqlite3")
    with TestClient(application) as client:
        headers = authenticated_client(client)
        token = headers["Authorization"].split(" ", 1)[1]
        user = application.state.auth_service.authenticate(token)
        monkeypatch.setenv("WORLDCORE_OMEGA_ADMINS", str(user["user_id"]))
        assert client.post("/omega/workers/start", headers=headers).status_code == 200
        assert application.state.omega_control_plane.snapshot()["status"] == "running"

    state = application.state.omega_control_plane.snapshot()
    assert state["status"] == "degraded"
    assert state["orchestration"]["closed"] is True
    assert state["workers"]["stopping"] is True
    assert state["workers"]["alive"] == 0


def test_omega_capacity_is_configurable_and_validated(tmp_path, monkeypatch):
    monkeypatch.setenv("WORLDCORE_OMEGA_WORKERS", "2")
    monkeypatch.setenv("WORLDCORE_OMEGA_MAX_RUNNING_PER_SCOPE", "4")
    orchestrator = AIOrchestrator()
    try:
        application = create_app(tmp_path / "omega-capacity.sqlite3", orchestrator)
        status = application.state.omega_control_plane.snapshot()
        assert status["capacity_policy"]["max_workers"] == 2
        assert status["capacity_policy"]["max_running_per_scope"] == 4
    finally:
        orchestrator.shutdown()


def test_omega_rejects_invalid_capacity_configuration(tmp_path, monkeypatch):
    monkeypatch.setenv("WORLDCORE_OMEGA_MAX_RUNNING_PER_SCOPE", "65")
    orchestrator = AIOrchestrator()
    try:
        with pytest.raises(ValueError, match="max_running_per_scope"):
            create_app(tmp_path / "omega-invalid-capacity.sqlite3", orchestrator)
    finally:
        orchestrator.shutdown()



def test_personal_task_api_reports_capacity_limit_as_http_429(tmp_path, monkeypatch):
    application = create_app(tmp_path / "task-capacity-api.sqlite3")
    client = TestClient(application)
    headers = authenticated_client(client)
    created = client.post(
        "/tasks",
        headers=headers,
        json={"prompt": "wait", "provider": "ollama", "model": "qwen"},
    ).json()
    monkeypatch.setattr(
        application.state.task_worker,
        "run_task",
        lambda *_args, **_kwargs: None,
    )

    response = client.post(
        f"/tasks/{created['task_id']}/run", headers=headers
    )
    assert response.status_code == 429
    assert "capacity" in response.json()["detail"].lower()



def test_personal_task_cancellation_and_dead_letter_api_are_account_scoped(tmp_path):
    client = TestClient(create_app(tmp_path / "task-reliability-api.sqlite3"))
    headers = authenticated_client(client)
    created = client.post(
        "/tasks", headers=headers,
        json={"prompt": "cancel", "provider": "ollama", "model": "qwen"},
    ).json()
    cancelled = client.post(
        f"/tasks/{created['task_id']}/cancel", headers=headers
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "failed"
    assert cancelled.json()["error"] == "TaskCancelled"

    permanent = client.post(
        "/tasks", headers=headers,
        json={"prompt": "permanent", "provider": "not-configured", "model": "test"},
    ).json()
    failed = client.post(
        f"/tasks/{permanent['task_id']}/run", headers=headers
    )
    assert failed.status_code == 502
    dead = client.get("/tasks/dead-letters/list", headers=headers)
    assert dead.status_code == 200
    assert any(
        item["task_id"] == permanent["task_id"]
        and item["error_code"] == "NoProviderConfigured"
        for item in dead.json()["dead_letters"]
    )
    assert all(
        item["task_id"] != created["task_id"]
        for item in dead.json()["dead_letters"]
    )
    client.post("/auth/register", json={
        "email": "other-dead-letter-user@example.com",
        "display_name": "Other User",
        "password": "another-long-secure-password",
    })
    other_login = client.post("/auth/login", json={
        "email": "other-dead-letter-user@example.com",
        "password": "another-long-secure-password",
    })
    other_headers = {
        "Authorization": f"Bearer {other_login.json()['access_token']}"
    }
    assert client.get(
        "/tasks/dead-letters/list", headers=other_headers
    ).json()["dead_letters"] == []
    assert client.post(
        f"/tasks/{permanent['task_id']}/cancel", headers=other_headers
    ).status_code == 404



def test_omega_exposes_configured_retry_backoff_policy(tmp_path, monkeypatch):
    monkeypatch.setenv("WORLDCORE_TASK_RETRY_BASE_SECONDS", "1.5")
    monkeypatch.setenv("WORLDCORE_TASK_RETRY_MAX_SECONDS", "12")
    application = create_app(tmp_path / "omega-retry-policy.sqlite3")
    policy = application.state.omega_control_plane.snapshot()["reliability_policy"]
    assert policy["retry_base_seconds"] == 1.5
    assert policy["retry_max_seconds"] == 12.0

def test_task_and_pico_apis_use_account_sessions_when_operator_token_is_configured(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("WORLDCORE_API_TOKEN", "operator-secret-for-legacy-routes")
    monkeypatch.setenv("WORLDCORE_READ_TOKEN", "readonly-secret-for-legacy-routes")
    client = TestClient(create_app(tmp_path / "account-session-api.sqlite3"))
    headers = authenticated_client(client)

    assert client.post(
        "/tasks",
        json={"prompt": "must be authenticated", "provider": "ollama", "model": "qwen"},
    ).status_code == 401
    created = client.post(
        "/tasks",
        headers=headers,
        json={"prompt": "account task", "provider": "ollama", "model": "qwen"},
    )
    assert created.status_code == 201

    assert client.post(
        "/pico/analyze",
        json={"metric_id": "cpu.load", "source": "local-agent", "values": [1, 2, 3]},
    ).status_code == 401
    analyzed = client.post(
        "/pico/analyze",
        headers=headers,
        json={"metric_id": "cpu.load", "source": "local-agent", "values": [1, 2, 3]},
    )
    assert analyzed.status_code == 200
