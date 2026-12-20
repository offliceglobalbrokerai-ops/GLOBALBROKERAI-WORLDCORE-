"""Authenticated CUSTOMER ACQUISITION X API contract tests."""
from fastapi.testclient import TestClient

from worldcore.app import create_app


PASSWORD = "secure-password-long-123"


def account(client, email, name):
    registered = client.post(
        "/auth/register",
        json={"email": email, "display_name": name, "password": PASSWORD},
    )
    assert registered.status_code in {200, 201}
    login = client.post("/auth/login", json={"email": email, "password": PASSWORD})
    assert login.status_code == 200
    token = {"Authorization": "Bearer " + login.json()["access_token"]}
    profile = client.get("/auth/me", headers=token)
    assert profile.status_code == 200
    return token, profile.json()["user_id"]


def organization(client, headers, name):
    response = client.post("/organizations", headers=headers, json={"name": name})
    assert response.status_code == 201
    return response.json()["organization_id"]


def test_acquisition_api_campaign_lead_attribution_and_followup(tmp_path):
    client = TestClient(create_app(tmp_path / "acquisition-api.sqlite3"))
    owner, owner_id = account(client, "acq-owner@example.test", "Acquisition Owner")
    org_id = organization(client, owner, "Acquisition Org")
    root = f"/organizations/{org_id}/acquisition"

    campaign = client.post(
        root + "/campaigns", headers=owner,
        json={"name": "Website launch", "channel": "website"},
    )
    assert campaign.status_code == 201
    campaign_id = campaign.json()["campaign_id"]

    source = client.post(
        root + "/sources", headers=owner,
        json={"source_type": "website", "name": "Main website"},
    )
    assert source.status_code == 201

    lead = client.post(
        f"/organizations/{org_id}/crm/entities", headers=owner,
        json={"entity_type": "lead", "display_name": "Prospect", "email": "prospect@example.test"},
    )
    assert lead.status_code == 201
    lead_id = lead.json()["entity_id"]

    attribution = client.post(
        f"{root}/leads/{lead_id}/attributions", headers=owner,
        json={"source_id": source.json()["source_id"], "campaign_id": campaign_id},
    )
    assert attribution.status_code == 201

    activity = client.post(
        f"{root}/leads/{lead_id}/activities", headers=owner,
        json={"activity_type": "call", "subject": "Discovery call", "body": "Needs a proposal"},
    )
    assert activity.status_code == 201
    assert client.get(
        f"{root}/leads/{lead_id}/activities", headers=owner
    ).json()["activities"]

    followup = client.post(
        f"{root}/leads/{lead_id}/followups", headers=owner,
        json={
            "assigned_to": owner_id,
            "due_at": "2027-01-05T10:00:00Z",
            "task_text": "Prepare proposal",
            "priority": 1,
        },
    )
    assert followup.status_code == 201
    queue = client.get(root + "/followups", headers=owner)
    assert queue.status_code == 200
    assert len(queue.json()["followups"]) == 1

    completed = client.patch(
        f"{root}/followups/{followup.json()['followup_id']}", headers=owner,
        json={"expected_version": 1, "status": "done"},
    )
    assert completed.status_code == 200
    assert completed.json()["status"] == "done"


def test_acquisition_api_enforces_roles_and_tenant_isolation(tmp_path):
    client = TestClient(create_app(tmp_path / "acquisition-roles.sqlite3"))
    owner, owner_id = account(client, "acq-admin@example.test", "Owner")
    member, member_id = account(client, "acq-member@example.test", "Member")
    org_id = organization(client, owner, "Tenant A")
    root = f"/organizations/{org_id}/acquisition"

    invite = client.post(
        f"/organizations/{org_id}/invitations", headers=owner,
        json={"email": "acq-member@example.test", "role": "member"},
    )
    assert invite.status_code == 201
    accepted = client.post(
        "/organizations/invitations/accept", headers=member,
        json={"token": invite.json()["invitation_token"]},
    )
    assert accepted.status_code == 200

    lead = client.post(
        f"/organizations/{org_id}/crm/entities", headers=owner,
        json={"entity_type": "lead", "display_name": "Tenant A Lead"},
    )
    assert lead.status_code == 201
    lead_id = lead.json()["entity_id"]

    assert client.post(
        root + "/sources", headers=member,
        json={"source_type": "website", "name": "Member source"},
    ).status_code == 403

    draft = client.post(
        root + "/campaigns", headers=member,
        json={"name": "Member draft", "channel": "website"},
    )
    assert draft.status_code == 201
    assert client.post(
        f"{root}/campaigns/{draft.json()['campaign_id']}/transition",
        headers=member, json={"expected_version": 1, "status": "scheduled"},
    ).status_code == 403

    own_task = client.post(
        f"{root}/leads/{lead_id}/followups", headers=member,
        json={
            "assigned_to": member_id,
            "due_at": "2027-01-06T10:00:00Z",
            "task_text": "Contact prospect",
        },
    )
    assert own_task.status_code == 201
    assert len(client.get(root + "/followups", headers=member).json()["followups"]) == 1

    other_org = organization(client, owner, "Tenant B")
    other_lead = client.post(
        f"/organizations/{other_org}/crm/entities", headers=owner,
        json={"entity_type": "lead", "display_name": "Tenant B Lead"},
    )
    assert other_lead.status_code == 201
    source = client.post(
        root + "/sources", headers=owner,
        json={"source_type": "manual", "name": "Manual source"},
    )
    assert source.status_code == 201
    cross_tenant = client.post(
        f"{root}/leads/{other_lead.json()['entity_id']}/attributions",
        headers=owner, json={"source_id": source.json()["source_id"]},
    )
    assert cross_tenant.status_code == 409

    assert client.get(root + "/campaigns").status_code == 401
