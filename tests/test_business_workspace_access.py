from fastapi.testclient import TestClient

from worldcore.app import create_app


def _login(client: TestClient, email: str) -> dict[str, str]:
    client.post("/auth/register", json={
        "email": email, "display_name": "Member", "password": "a-long-secure-password"
    })
    response = client.post("/auth/login", json={
        "email": email, "password": "a-long-secure-password"
    })
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_business_workspace_requires_organization_membership(tmp_path) -> None:
    client = TestClient(create_app(tmp_path / "business.sqlite3"))
    owner = _login(client, "owner@example.com")
    outsider = _login(client, "outsider@example.com")

    organization = client.post("/organizations", headers=owner, json={"name": "Example firm"})
    assert organization.status_code == 201
    organization_id = organization.json()["organization_id"]

    created = client.post(
        f"/business/tasks?organization_id={organization_id}",
        headers=owner,
        json={"title": "Prepare client file", "priority": "high"},
    )
    assert created.status_code == 201

    denied = client.get(
        f"/business/overview?organization_id={organization_id}", headers=outsider
    )
    assert denied.status_code == 403


def test_business_workspace_requires_member_role_for_writes(tmp_path) -> None:
    client = TestClient(create_app(tmp_path / "business.sqlite3"))
    owner = _login(client, "owner@example.com")
    viewer = _login(client, "viewer@example.com")

    organization = client.post("/organizations", headers=owner, json={"name": "Example firm"})
    organization_id = organization.json()["organization_id"]
    invite = client.post(
        f"/organizations/{organization_id}/invitations",
        headers=owner,
        json={"email": "viewer@example.com", "role": "viewer"},
    )
    assert invite.status_code == 201
    accepted = client.post(
        "/organizations/invitations/accept",
        headers=viewer,
        json={"token": invite.json()["invitation_token"]},
    )
    assert accepted.status_code == 200

    denied = client.post(
        f"/business/tasks?organization_id={organization_id}",
        headers=viewer,
        json={"title": "Should not be created"},
    )
    assert denied.status_code == 403
