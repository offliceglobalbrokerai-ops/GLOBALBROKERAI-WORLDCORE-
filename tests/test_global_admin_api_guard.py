import sqlite3

from fastapi.testclient import TestClient

from worldcore.app import create_app


def _account(client: TestClient, email: str) -> str:
    created = client.post(
        "/auth/register",
        json={"email": email, "display_name": "Security Test", "password": "a-long-secure-password"},
    )
    assert created.status_code == 201
    login = client.post(
        "/auth/login",
        json={"email": email, "password": "a-long-secure-password"},
    )
    assert login.status_code == 200
    return login.json()["access_token"]


def _grant_global_admin(database_path, user_id: str) -> None:
    with sqlite3.connect(database_path) as db:
        db.execute(
            "INSERT INTO jurisdiction_global_roles(user_id, role, granted_by) VALUES (?, 'global_admin', 'test-bootstrap')",
            (user_id,),
        )


def test_global_control_plane_requires_authenticated_global_admin(tmp_path, monkeypatch):
    monkeypatch.delenv("WORLDCORE_API_TOKEN", raising=False)
    monkeypatch.delenv("WORLDCORE_READ_TOKEN", raising=False)
    database = tmp_path / "global-admin.sqlite3"
    client = TestClient(create_app(database))

    assert client.get("/kernel/modules").status_code == 401
    assert client.get("/plugins").status_code == 401
    assert client.get("/intelligence/records").status_code == 401
    assert client.get("/tasks").status_code == 401

    token = _account(client, "ordinary@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    assert client.get("/kernel/modules", headers=headers).status_code == 403
    assert client.get("/plugins", headers=headers).status_code == 403
    assert client.get("/intelligence/records", headers=headers).status_code == 403
    assert client.get("/tasks", headers=headers).status_code == 403


def test_global_admin_can_access_control_plane_and_global_tasks(tmp_path, monkeypatch):
    monkeypatch.delenv("WORLDCORE_API_TOKEN", raising=False)
    monkeypatch.delenv("WORLDCORE_READ_TOKEN", raising=False)
    database = tmp_path / "global-admin-allowed.sqlite3"
    client = TestClient(create_app(database))

    token = _account(client, "admin@example.com")
    user = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"}).json()
    _grant_global_admin(database, user["user_id"])
    headers = {"Authorization": f"Bearer {token}"}

    assert client.get("/kernel/modules", headers=headers).status_code == 200
    assert client.get("/plugins", headers=headers).status_code == 200
    assert client.get("/intelligence/records", headers=headers).status_code == 200
    assert client.post(
        "/tasks",
        headers=headers,
        json={"prompt": "security test", "provider": "ollama", "model": "local"},
    ).status_code == 201
