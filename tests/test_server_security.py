"""Server binding and API authentication regression tests."""

from fastapi.testclient import TestClient

from worldcore.app import create_app
from worldcore.server import validate_bind


def test_server_defaults_to_loopback_and_rejects_remote_without_strong_token() -> None:
    validate_bind("127.0.0.1", "")
    validate_bind("::1", "")
    try:
        validate_bind("0.0.0.0", "")
    except ValueError as exc:
        assert "WORLDCORE_API_TOKEN" in str(exc)
    else:
        raise AssertionError("remote bind unexpectedly accepted without token")


def test_server_requires_at_least_32_character_token_for_remote_bind() -> None:
    try:
        validate_bind("0.0.0.0", "short")
    except ValueError:
        pass
    else:
        raise AssertionError("weak token unexpectedly accepted")
    validate_bind("0.0.0.0", "x" * 32)


def test_api_token_protects_routes_but_keeps_health_check_open(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("WORLDCORE_API_TOKEN", "test-token-with-more-than-32-characters")
    client = TestClient(create_app(tmp_path / "auth.sqlite3"))

    assert client.get("/health").status_code == 200
    assert client.get("/kernel/status").status_code == 401
    assert client.get("/plugins").status_code == 401

    headers = {"Authorization": "Bearer test-token-with-more-than-32-characters"}
    assert client.get("/kernel/status", headers=headers).status_code == 200
    assert client.get("/plugins", headers=headers).status_code == 200


def test_api_token_rejects_invalid_and_malformed_authorization(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("WORLDCORE_API_TOKEN", "correct-token-with-more-than-32-characters")
    client = TestClient(create_app(tmp_path / "auth-invalid.sqlite3"))

    for header in ("", "Basic abc", "Bearer wrong-token"):
        response = client.get("/kernel/modules", headers={"Authorization": header})
        assert response.status_code == 401
        assert response.headers["www-authenticate"] == "Bearer"


def test_read_only_token_can_read_but_cannot_mutate(tmp_path, monkeypatch) -> None:
    monkeypatch.delenv("WORLDCORE_API_TOKEN", raising=False)
    monkeypatch.setenv("WORLDCORE_READ_TOKEN", "read-only-secret")
    client = TestClient(create_app(tmp_path / "read-only.sqlite3"))
    headers = {"Authorization": "Bearer read-only-secret"}

    assert client.get("/kernel/status", headers=headers).status_code == 200
    assert client.get("/plugins", headers=headers).status_code == 200
    denied = client.post(
        "/kernel/modules",
        json={"module_id": "read-only", "version": "1.0.0"},
        headers=headers,
    )
    assert denied.status_code == 403



def test_read_only_token_cannot_read_task_prompts_or_results(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("WORLDCORE_API_TOKEN", "administrator-token-with-more-than-32-characters")
    monkeypatch.setenv("WORLDCORE_READ_TOKEN", "read-only-secret")
    client = TestClient(create_app(tmp_path / "read-only-tasks.sqlite3"))
    admin = {"Authorization": "Bearer administrator-token-with-more-than-32-characters"}
    reader = {"Authorization": "Bearer read-only-secret"}

    created = client.post(
        "/tasks",
        json={"prompt": "private tenant task content", "provider": "ollama", "model": "qwen"},
        headers=admin,
    )
    assert created.status_code == 201
    task_id = created.json()["task_id"]

    assert client.get("/tasks", headers=reader).status_code == 403
    assert client.get(f"/tasks/{task_id}", headers=reader).status_code == 403
    assert client.get("/tasks", headers=admin).status_code == 200
    assert client.get(f"/tasks/{task_id}", headers=admin).status_code == 200
