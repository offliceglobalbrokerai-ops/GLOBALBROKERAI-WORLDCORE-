"""Account isolation and lifecycle tests for the assistant workspace API."""
from fastapi.testclient import TestClient

from worldcore.app import create_app


def _account(client: TestClient, email: str) -> dict[str, str]:
    created = client.post("/auth/register", json={
        "email": email,
        "display_name": email.split("@")[0],
        "password": "a-long-secure-password",
    })
    assert created.status_code == 201
    login = client.post("/auth/login", json={
        "email": email,
        "password": "a-long-secure-password",
    })
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def test_personal_event_task_and_preferences_are_persisted(tmp_path) -> None:
    client = TestClient(create_app(tmp_path / "assistant.sqlite3"))
    headers = _account(client, "alice@example.com")

    event = client.post("/personal/events", headers=headers, json={
        "title": "Client meeting",
        "starts_at": "2026-12-20T09:00:00+01:00",
        "ends_at": "2026-12-20T10:00:00+01:00",
        "location": "Ostrava",
        "notes": "Bring the file",
    })
    assert event.status_code == 201
    assert event.json()["title"] == "Client meeting"

    task = client.post("/personal/tasks", headers=headers, json={
        "title": "Prepare documents",
        "priority": "high",
    })
    assert task.status_code == 201
    assert task.json()["status"] == "open"

    preferences = client.put("/personal/preferences", headers=headers, json={
        "locale": "cs-CZ",
        "timezone": "Europe/Prague",
        "response_style": "concise",
        "morning_briefing_enabled": True,
        "morning_briefing_time": "06:45",
    })
    assert preferences.status_code == 200
    assert preferences.json()["locale"] == "cs-CZ"
    assert preferences.json()["morning_briefing_time"] == "06:45"

    overview = client.get("/personal/overview", headers=headers)
    assert overview.status_code == 200
    assert len(overview.json()["events"]) == 1
    assert len(overview.json()["tasks"]) == 1


def test_personal_records_are_isolated_between_accounts(tmp_path) -> None:
    client = TestClient(create_app(tmp_path / "assistant.sqlite3"))
    alice = _account(client, "alice@example.com")
    bob = _account(client, "bob@example.com")

    created = client.post("/personal/tasks", headers=alice, json={"title": "Private task"})
    assert created.status_code == 201

    alice_tasks = client.get("/personal/tasks", headers=alice).json()["tasks"]
    bob_tasks = client.get("/personal/tasks", headers=bob).json()["tasks"]
    assert [item["title"] for item in alice_tasks] == ["Private task"]
    assert bob_tasks == []


def test_personal_api_requires_account_session(tmp_path) -> None:
    client = TestClient(create_app(tmp_path / "assistant.sqlite3"))
    assert client.get("/personal/overview").status_code == 401
    assert client.get("/business/overview").status_code == 401


def test_event_rejects_naive_or_reversed_datetimes(tmp_path) -> None:
    client = TestClient(create_app(tmp_path / "assistant.sqlite3"))
    headers = _account(client, "alice@example.com")

    naive = client.post("/personal/events", headers=headers, json={
        "title": "No timezone",
        "starts_at": "2026-12-20T09:00:00",
        "ends_at": "2026-12-20T10:00:00",
    })
    assert naive.status_code == 422

    reversed_times = client.post("/personal/events", headers=headers, json={
        "title": "Reversed",
        "starts_at": "2026-12-20T10:00:00+01:00",
        "ends_at": "2026-12-20T09:00:00+01:00",
    })
    assert reversed_times.status_code == 422


def test_personal_task_update_and_delete_are_account_scoped(tmp_path) -> None:
    client = TestClient(create_app(tmp_path / "assistant.sqlite3"))
    alice = _account(client, "alice@example.com")
    bob = _account(client, "bob@example.com")

    created = client.post("/personal/tasks", headers=alice, json={"title": "Follow up"})
    task_id = created.json()["task_id"]

    forbidden_update = client.patch(
        f"/personal/tasks/{task_id}", headers=bob, json={"status": "done"}
    )
    forbidden_delete = client.delete(f"/personal/tasks/{task_id}", headers=bob)
    assert forbidden_update.status_code == 404
    assert forbidden_delete.status_code == 404

    updated = client.patch(
        f"/personal/tasks/{task_id}", headers=alice, json={"status": "done"}
    )
    assert updated.status_code == 200
    assert updated.json()["status"] == "done"
    assert client.delete(f"/personal/tasks/{task_id}", headers=alice).json()["deleted"] is True
