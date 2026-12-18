import pytest
from fastapi.testclient import TestClient

from worldcore.app import create_app
from worldcore.jurisdiction_rules import JurisdictionRule
from worldcore.organization_jurisdiction_governance import OrganizationJurisdictionGovernance

PASSWORD = "secure-password-long-123"


def rule(**kwargs):
    values = dict(country_code="CZ", jurisdiction_code="COUNTRY", rule_type="privacy",
                  rule_id="tenant-privacy", version=1)
    values.update(kwargs)
    return JurisdictionRule(**values)


def test_proposals_are_partitioned_by_organization(tmp_path):
    store = OrganizationJurisdictionGovernance(tmp_path / "tenant-rules.db")
    first = store.propose("org-a", rule(), proposer="author")
    assert store.get("org-a", first["proposal_id"]) is not None
    assert store.get("org-b", first["proposal_id"]) is None
    with pytest.raises(KeyError):
        store.approve("org-b", first["proposal_id"], approver="reviewer-a")


def test_two_distinct_organization_reviewers_are_required(tmp_path):
    store = OrganizationJurisdictionGovernance(tmp_path / "tenant-rules.db")
    proposal = store.propose("org-a", rule(), proposer="author")
    first = store.approve("org-a", proposal["proposal_id"], approver="reviewer-a")
    assert first["status"] == "pending" and first["approval_count"] == 1
    second = store.approve("org-a", proposal["proposal_id"], approver="reviewer-b")
    assert second["status"] == "approved" and second["approval_count"] == 2


def test_proposer_cannot_approve_and_rejection_closes(tmp_path):
    store = OrganizationJurisdictionGovernance(tmp_path / "tenant-rules.db")
    proposal = store.propose("org-a", rule(), proposer="author")
    with pytest.raises(ValueError):
        store.approve("org-a", proposal["proposal_id"], approver="author")
    rejected = store.approve("org-a", proposal["proposal_id"], approver="reviewer-a", decision="reject")
    assert rejected["status"] == "rejected"
    with pytest.raises(ValueError):
        store.approve("org-a", proposal["proposal_id"], approver="reviewer-b")


def register_login(client, email):
    response = client.post("/auth/register", json={
        "email": email, "display_name": email.split("@")[0], "password": PASSWORD,
    })
    assert response.status_code == 201
    user_id = response.json()["user_id"]
    login = client.post("/auth/login", json={"email": email, "password": PASSWORD})
    assert login.status_code == 200
    return user_id, {"Authorization": "Bearer " + login.json()["access_token"]}


def test_organization_api_enforces_membership_and_admin_scope(tmp_path):
    client = TestClient(create_app(tmp_path / "tenant-api.db"))
    owner_id, owner = register_login(client, "owner@example.com")
    outsider_id, outsider = register_login(client, "outsider@example.com")
    reviewer_a_id, reviewer_a = register_login(client, "reviewer-a@example.com")
    reviewer_b_id, reviewer_b = register_login(client, "reviewer-b@example.com")
    org = client.post("/organizations", headers=owner, json={"name": "Tenant A"})
    assert org.status_code == 201
    organization_id = org.json()["organization_id"]
    members = client.app.state.organization_store
    members.add_member(organization_id, reviewer_a_id, "admin")
    members.add_member(organization_id, reviewer_b_id, "admin")

    payload = {
        "country_code": "CZ", "jurisdiction_code": "COUNTRY",
        "rule_type": "privacy", "rule_id": "tenant-api", "version": 1,
    }
    denied = client.post(
        f"/organizations/{organization_id}/jurisdiction/governance/proposals",
        headers=outsider, json=payload,
    )
    assert denied.status_code == 403
    created = client.post(
        f"/organizations/{organization_id}/jurisdiction/governance/proposals",
        headers=owner, json=payload,
    )
    assert created.status_code == 201
    proposal_id = created.json()["proposal"]["proposal_id"]
    first = client.post(
        f"/organizations/{organization_id}/jurisdiction/governance/proposals/{proposal_id}/decision",
        headers=reviewer_a, json={"decision": "approve"},
    )
    assert first.status_code == 200 and first.json()["proposal"]["status"] == "pending"
    second = client.post(
        f"/organizations/{organization_id}/jurisdiction/governance/proposals/{proposal_id}/decision",
        headers=reviewer_b, json={"decision": "approve"},
    )
    assert second.status_code == 200 and second.json()["proposal"]["status"] == "approved"
    hidden = client.get(
        f"/organizations/{organization_id}/jurisdiction/governance/proposals/{proposal_id}",
        headers=outsider,
    )
    assert hidden.status_code == 404
