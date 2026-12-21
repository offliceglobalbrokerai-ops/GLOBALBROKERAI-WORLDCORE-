"""HTTP-level regression tests for authentication throttling."""
from fastapi.testclient import TestClient

from worldcore.app import create_app


def test_login_endpoint_returns_429_after_ten_attempts_from_same_client(tmp_path, monkeypatch):
    monkeypatch.setenv("WORLDCORE_API_TOKEN", "operator-secret-that-is-long-enough-123456")
    client = TestClient(create_app(tmp_path / "auth-rate-limit.sqlite3"))
    payload = {"email": "missing@example.com", "password": "not-a-valid-password"}

    for _ in range(10):
        response = client.post("/auth/login", json=payload)
        assert response.status_code == 401

    limited = client.post("/auth/login", json=payload)
    assert limited.status_code == 429
    assert "Too many authentication attempts" in limited.json()["detail"]
