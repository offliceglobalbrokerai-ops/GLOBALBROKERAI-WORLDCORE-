"""Authenticated ownership boundaries for OMEGA agent task endpoints."""

from fastapi.testclient import TestClient

from worldcore.app import create_app


def _account(client, email):
    response = client.post("/auth/register", json={
        "email": email,
        "display_name": email.split("@")[0],
        "password": "a-long-secure-password",
    })
    assert response.status_code == 201
    login = client.post("/auth/login", json={
        "email": email,
        "password": "a-long-secure-password",
    })
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def test_personal_agent_tasks_are_bound_to_authenticated_account(tmp_path):
    client = TestClient(create_app(tmp_path / "agent-api.sqlite3"))
    first = _account(client, "first@example.com")
    second = _account(client, "second@example.com")

    created = client.post("/omega/agent-tasks", headers=first, json={
        "task_id": "personal-owned",
        "agent_id": "agent-15",
        "objective": "Run my private verification",
    })
    assert created.status_code == 201
    assert created.json()["tenant_id"] == "personal"

    assert client.get("/omega/agent-tasks", headers=first).json()["tasks"][0]["task_id"] == "personal-owned"
    assert client.get("/omega/agent-tasks/personal-owned", headers=second).status_code == 404
    assert client.get("/omega/agent-tasks", headers=second).json()["tasks"] == []


def test_organization_agent_tasks_require_membership_and_remain_owner_scoped(tmp_path):
    client = TestClient(create_app(tmp_path / "agent-org-api.sqlite3"))
    owner = _account(client, "owner@example.com")
    member = _account(client, "member@example.com")
    outsider = _account(client, "outsider@example.com")

    owner_id = client.get("/auth/me", headers=owner).json()["user_id"]
    member_id = client.get("/auth/me", headers=member).json()["user_id"]
    organization = client.app.state.organization_store.create_organization(
        name="Agent Task Tenant", created_by=owner_id
    )
    organization_id = organization["organization_id"]
    client.app.state.organization_store.add_member(organization_id, member_id, "viewer")

    created = client.post(
        f"/organizations/{organization_id}/omega/agent-tasks",
        headers=owner,
        json={
            "task_id": "tenant-owned",
            "agent_id": "agent-03",
            "objective": "Tenant private work",
        },
    )
    assert created.status_code == 201
    assert created.json()["tenant_id"] == organization_id

    # A member can enter the tenant but cannot read another user's private task.
    assert client.get(
        f"/organizations/{organization_id}/omega/agent-tasks/tenant-owned",
        headers=member,
    ).status_code == 404
    assert client.get(
        f"/organizations/{organization_id}/omega/agent-tasks",
        headers=member,
    ).json()["tasks"] == []
    assert client.post(
        f"/organizations/{organization_id}/omega/agent-tasks",
        headers=outsider,
        json={
            "task_id": "outsider-task",
            "agent_id": "agent-03",
            "objective": "Unauthorized",
        },
    ).status_code == 403


def test_agent_task_endpoints_reject_missing_or_invalid_account_sessions(tmp_path):
    client = TestClient(create_app(tmp_path / "agent-auth-api.sqlite3"))
    payload = {
        "task_id": "no-session",
        "agent_id": "agent-15",
        "objective": "Must not be accepted",
    }
    assert client.post("/omega/agent-tasks", json=payload).status_code == 401
    assert client.get("/omega/agent-tasks").status_code == 401


def test_personal_task_audit_is_owner_scoped(tmp_path):
    client = TestClient(create_app(tmp_path / "agent-audit-api.sqlite3"))
    first = _account(client, "audit-first@example.com")
    second = _account(client, "audit-second@example.com")
    created = client.post("/omega/agent-tasks", headers=first, json={
        "task_id": "audit-personal",
        "agent_id": "agent-15",
        "objective": "Audit my task",
    })
    assert created.status_code == 201

    events = client.get(
        "/omega/agent-tasks/audit-personal/events", headers=first
    )
    assert events.status_code == 200
    assert [event["event_type"] for event in events.json()["events"]] == ["created"]
    assert client.get(
        "/omega/agent-tasks/audit-personal/events", headers=second
    ).status_code == 404
