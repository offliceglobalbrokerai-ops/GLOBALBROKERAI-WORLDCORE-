"""Authenticated personal notification inbox API tests."""
from fastapi.testclient import TestClient
from worldcore.app import create_app


PASSWORD = "secure-password-long-123"


def account(client, email, name):
    client.post("/auth/register", json={
        "email": email, "display_name": name, "password": PASSWORD,
    })
    response = client.post("/auth/login", json={"email": email, "password": PASSWORD})
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def test_personal_notification_inbox_requires_authentication(tmp_path):
    client = TestClient(create_app(tmp_path / "notifications-api.sqlite3"))
    assert client.get("/notifications").status_code == 401
    assert client.post("/notifications", json={
        "event_type": "system.notice", "title": "Notice",
    }).status_code == 401


def test_personal_notification_create_list_read_and_preferences(tmp_path):
    client = TestClient(create_app(tmp_path / "notifications-api.sqlite3"))
    headers = account(client, "notify@example.com", "Notify")
    created = client.post("/notifications", headers=headers, json={
        "event_type": "task.completed",
        "title": "Task completed",
        "body": "The report is ready.",
        "payload": {"task_id": "task-1"},
        "idempotency_key": "task-1-completed",
    })
    assert created.status_code == 201
    notification_id = created.json()["notification_id"]
    assert created.json()["payload"] == {"task_id": "task-1"}
    listed = client.get("/notifications?unread_only=true", headers=headers)
    assert listed.status_code == 200
    assert len(listed.json()["notifications"]) == 1
    marked = client.patch(f"/notifications/{notification_id}/read", headers=headers)
    assert marked.status_code == 200
    assert marked.json()["is_read"] is True
    assert client.get("/notifications?unread_only=true", headers=headers).json()["notifications"] == []
    disabled = client.put("/notifications/preferences", headers=headers, json={
        "in_app_enabled": False,
    })
    assert disabled.status_code == 200
    rejected = client.post("/notifications", headers=headers, json={
        "event_type": "message.new", "title": "New message",
    })
    assert rejected.status_code == 409


def test_personal_notification_inbox_isolated_between_users(tmp_path):
    client = TestClient(create_app(tmp_path / "notifications-api.sqlite3"))
    first = account(client, "first@example.com", "First")
    second = account(client, "second@example.com", "Second")
    created = client.post("/notifications", headers=first, json={
        "event_type": "private.notice", "title": "Private",
    })
    notification_id = created.json()["notification_id"]
    assert client.get("/notifications", headers=second).json()["notifications"] == []
    assert client.patch(
        f"/notifications/{notification_id}/read", headers=second,
    ).status_code == 404
