"""Organization notification inbox authorization tests."""
from fastapi.testclient import TestClient
from worldcore.app import create_app


PASSWORD = "secure-password-long-123"


def account(client, email, name):
    client.post("/auth/register", json={
        "email": email, "display_name": name, "password": PASSWORD,
    })
    response = client.post("/auth/login", json={"email": email, "password": PASSWORD})
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def test_organization_notifications_require_membership_and_are_user_scoped(tmp_path):
    client = TestClient(create_app(tmp_path / "org-notifications.sqlite3"))
    owner = account(client, "owner@example.com", "Owner")
    member = account(client, "member@example.com", "Member")
    stranger = account(client, "stranger@example.com", "Stranger")
    organization = client.post(
        "/organizations", headers=owner, json={"name": "Acme"}
    ).json()
    organization_id = organization["organization_id"]
    invite = client.post(
        f"/organizations/{organization_id}/invitations",
        headers=owner,
        json={"email": "member@example.com", "role": "member"},
    ).json()
    accepted = client.post(
        "/organizations/invitations/accept",
        headers=member,
        json={"token": invite["invitation_token"]},
    )
    assert accepted.status_code == 200

    created = client.post(
        f"/organizations/{organization_id}/notifications",
        headers=owner,
        json={"event_type": "project.created", "title": "Project created"},
    )
    assert created.status_code == 201
    assert client.get(
        f"/organizations/{organization_id}/notifications", headers=owner,
    ).json()["notifications"][0]["notification_id"] == created.json()["notification_id"]
    # Organization inboxes are per-user, not broadcast to every member.
    assert client.get(
        f"/organizations/{organization_id}/notifications", headers=member,
    ).json()["notifications"] == []
    assert client.get(
        f"/organizations/{organization_id}/notifications", headers=stranger,
    ).status_code == 403
