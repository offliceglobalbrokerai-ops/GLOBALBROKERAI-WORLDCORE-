"""Network-boundary tests for the local-first API token middleware."""

from fastapi.testclient import TestClient

from worldcore.app import create_app


def test_loopback_development_api_remains_available_without_operator_token(tmp_path):
    client = TestClient(create_app(tmp_path / "loopback.sqlite3"))
    response = client.get("/kernel/modules")
    assert response.status_code == 200


def test_remote_legacy_api_requires_operator_token_by_default(tmp_path):
    client = TestClient(
        create_app(tmp_path / "remote.sqlite3"),
        client=("203.0.113.10", 43120),
    )
    response = client.get("/kernel/modules")
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_remote_legacy_api_accepts_configured_operator_token(tmp_path, monkeypatch):
    token = "operator-secret-that-is-long-enough-123456"
    monkeypatch.setenv("WORLDCORE_API_TOKEN", token)
    client = TestClient(
        create_app(tmp_path / "remote-authenticated.sqlite3"),
        client=("203.0.113.10", 43120),
    )
    response = client.get(
        "/kernel/modules", headers={"Authorization": f"Bearer {token}"}
    )
    assert response.status_code == 200


def test_remote_account_routes_still_require_account_session(tmp_path):
    client = TestClient(
        create_app(tmp_path / "remote-account.sqlite3"),
        client=("203.0.113.10", 43120),
    )
    response = client.get("/auth/me")
    assert response.status_code == 401


def test_remote_health_check_remains_public(tmp_path):
    client = TestClient(
        create_app(tmp_path / "remote-health.sqlite3"),
        client=("203.0.113.10", 43120),
    )
    response = client.get("/health")
    assert response.status_code == 200
