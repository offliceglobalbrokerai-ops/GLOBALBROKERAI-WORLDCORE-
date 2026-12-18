"""Authenticated customer-account API tests."""
from fastapi.testclient import TestClient
from worldcore.app import create_app


PASSWORD = "secure-password-long-123"


def account(client, email, name):
    client.post("/auth/register", json={
        "email": email, "display_name": name, "password": PASSWORD,
    })
    response = client.post("/auth/login", json={"email": email, "password": PASSWORD})
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def test_person_commerce_account_uses_authenticated_identity(tmp_path):
    client = TestClient(create_app(tmp_path / "commerce-api.sqlite3"))
    headers = account(client, "person@example.com", "Person")
    created = client.post("/commerce/account", headers=headers, json={
        "country_code": "cz", "preferred_locale": "cs-CZ",
        "currency_code": "czk", "billing_name": "Person",
        # Untrusted identity fields are ignored; identity comes from the session.
        "principal_id": "attacker-controlled",
    })
    assert created.status_code == 201
    assert created.json()["principal_type"] == "person"
    assert created.json()["principal_id"] != "attacker-controlled"
    assert created.json()["country_code"] == "CZ"
    assert client.get("/commerce/account", headers=headers).json()["customer_id"] == created.json()["customer_id"]
    updated = client.patch("/commerce/account", headers=headers, json={"currency_code": "EUR"})
    assert updated.status_code == 200
    assert updated.json()["currency_code"] == "EUR"


def test_person_commerce_account_requires_session(tmp_path):
    client = TestClient(create_app(tmp_path / "commerce-api.sqlite3"))
    assert client.post("/commerce/account", json={}).status_code == 401
    assert client.get("/commerce/account").status_code == 401


def test_business_commerce_account_enforces_membership_roles(tmp_path):
    client = TestClient(create_app(tmp_path / "commerce-api.sqlite3"))
    owner = account(client, "owner@example.com", "Owner")
    viewer = account(client, "viewer@example.com", "Viewer")
    created_org = client.post("/organizations", headers=owner, json={"name": "Acme"})
    organization_id = created_org.json()["organization_id"]
    invitation = client.post(
        f"/organizations/{organization_id}/invitations", headers=owner,
        json={"email": "viewer@example.com", "role": "viewer"},
    )
    accepted = client.post("/organizations/invitations/accept", headers=viewer,
                           json={"token": invitation.json()["invitation_token"]})
    assert accepted.status_code == 200

    denied = client.post(
        f"/organizations/{organization_id}/commerce-account", headers=viewer,
        json={"country_code": "US"},
    )
    assert denied.status_code == 403

    business = client.post(
        f"/organizations/{organization_id}/commerce-account", headers=owner,
        json={"country_code": "us", "currency_code": "usd"},
    )
    assert business.status_code == 201
    assert business.json()["principal_type"] == "business"
    assert business.json()["principal_id"] == organization_id

    read = client.get(
        f"/organizations/{organization_id}/commerce-account", headers=viewer,
    )
    assert read.status_code == 200
    assert read.json()["customer_id"] == business.json()["customer_id"]

    update_denied = client.patch(
        f"/organizations/{organization_id}/commerce-account", headers=viewer,
        json={"currency_code": "EUR"},
    )
    assert update_denied.status_code == 403


def test_business_commerce_account_does_not_disclose_other_organizations(tmp_path):
    client = TestClient(create_app(tmp_path / "commerce-api.sqlite3"))
    owner = account(client, "owner@example.com", "Owner")
    stranger = account(client, "stranger@example.com", "Stranger")
    org = client.post("/organizations", headers=owner, json={"name": "Private"})
    organization_id = org.json()["organization_id"]
    assert client.get(
        f"/organizations/{organization_id}/commerce-account", headers=stranger,
    ).status_code == 403
