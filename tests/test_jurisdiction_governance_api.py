from fastapi.testclient import TestClient

from worldcore.app import create_app


PASSWORD = "secure-password-long-123"


def register_and_login(client, email, name):
    created = client.post("/auth/register", json={
        "email": email, "display_name": name, "password": PASSWORD,
    })
    assert created.status_code == 201
    user_id = created.json()["user_id"]
    logged_in = client.post("/auth/login", json={"email": email, "password": PASSWORD})
    assert logged_in.status_code == 200
    return user_id, {"Authorization": "Bearer " + logged_in.json()["access_token"]}


def proposal_payload():
    return {
        "country_code": "CZ",
        "jurisdiction_code": "COUNTRY",
        "rule_type": "privacy",
        "rule_id": "governance-api-test",
        "version": 1,
        "status": "unverified",
        "decision": "manual_review_required",
    }


def test_governance_api_requires_login_and_allowlisted_global_reviewer(tmp_path, monkeypatch):
    client = TestClient(create_app(tmp_path / "governance-api.sqlite3"))
    assert client.post("/jurisdiction/governance/proposals", json=proposal_payload()).status_code == 401

    author_id, author = register_and_login(client, "author@example.com", "Author")
    reviewer_a_id, reviewer_a = register_and_login(client, "reviewer-a@example.com", "Reviewer A")
    reviewer_b_id, reviewer_b = register_and_login(client, "reviewer-b@example.com", "Reviewer B")
    stranger_id, stranger = register_and_login(client, "stranger@example.com", "Stranger")

    admin_id, _ = register_and_login(client, "global-admin@example.com", "Global Admin")
    access = client.app.state.jurisdiction_access
    access.seed_from_environment(admins=admin_id)
    access.grant(actor_id=admin_id, subject_user_id=reviewer_a_id, role="reviewer")
    access.grant(actor_id=admin_id, subject_user_id=reviewer_b_id, role="reviewer")
    created = client.post("/jurisdiction/governance/proposals", headers=author,
                          json=proposal_payload())
    assert created.status_code == 201
    proposal = created.json()["proposal"]
    assert proposal["proposer"] == author_id
    assert created.json()["audit_dispatch"]["delivered"] == 1

    denied = client.post(
        f"/jurisdiction/governance/proposals/{proposal['proposal_id']}/decision",
        headers=stranger, json={"decision": "approve"},
    )
    assert denied.status_code == 403

    first = client.post(
        f"/jurisdiction/governance/proposals/{proposal['proposal_id']}/decision",
        headers=reviewer_a, json={"decision": "approve"},
    )
    assert first.status_code == 200
    assert first.json()["proposal"]["status"] == "pending"

    second = client.post(
        f"/jurisdiction/governance/proposals/{proposal['proposal_id']}/decision",
        headers=reviewer_b, json={"decision": "approve"},
    )
    assert second.status_code == 200
    assert second.json()["proposal"]["status"] == "approved"

    audit = client.app.state.kernel.list_audit(limit=100)
    decisions = [item for item in audit if item["action"] == "jurisdiction_rule.review_decided"]
    assert {item["actor_id"] for item in decisions} == {reviewer_a_id, reviewer_b_id}
    assert client.app.state.kernel.audit_integrity()["ok"] is True


def test_governance_api_fails_closed_when_no_global_reviewer_role_exists(tmp_path, monkeypatch):
    monkeypatch.delenv("WORLDCORE_JURISDICTION_REVIEWERS", raising=False)
    monkeypatch.delenv("WORLDCORE_JURISDICTION_ADMINS", raising=False)
    client = TestClient(create_app(tmp_path / "governance-no-reviewers.sqlite3"))
    _, user = register_and_login(client, "user@example.com", "User")
    created = client.post("/jurisdiction/governance/proposals", headers=user,
                          json=proposal_payload())
    assert created.status_code == 201
    proposal_id = created.json()["proposal"]["proposal_id"]
    denied = client.post(
        f"/jurisdiction/governance/proposals/{proposal_id}/decision",
        headers=user, json={"decision": "approve"},
    )
    assert denied.status_code == 403


def test_governance_review_schedule_requires_global_reviewer_role(tmp_path, monkeypatch):
    monkeypatch.delenv("WORLDCORE_JURISDICTION_REVIEWERS", raising=False)
    monkeypatch.delenv("WORLDCORE_JURISDICTION_ADMINS", raising=False)
    client = TestClient(create_app(tmp_path / "governance-schedule.sqlite3"))
    _, user = register_and_login(client, "reviewer@example.com", "Reviewer")
    response = client.get("/jurisdiction/governance/review-schedule", headers=user)
    assert response.status_code == 403



def test_global_role_management_api_requires_admin_and_audits_changes(tmp_path):
    client = TestClient(create_app(tmp_path / "governance-roles-api.sqlite3"))
    admin_id, _ = register_and_login(client, "admin@example.com", "Admin")
    reviewer_id, reviewer = register_and_login(client, "reviewer@example.com", "Reviewer")
    outsider_id, outsider = register_and_login(client, "outsider@example.com", "Outsider")
    access = client.app.state.jurisdiction_access
    access.seed_from_environment(admins=admin_id)
    admin_user = client.app.state.auth_service.store.get_user(admin_id)
    admin_token = client.app.state.auth_service.login(
        email=admin_user["email"], password=PASSWORD
    )[1]
    admin = {"Authorization": "Bearer " + admin_token}

    denied = client.post("/jurisdiction/governance/roles", headers=outsider,
                         json={"user_id": reviewer_id, "role": "reviewer"})
    assert denied.status_code == 403

    granted = client.post("/jurisdiction/governance/roles", headers=admin,
                          json={"user_id": reviewer_id, "role": "reviewer"})
    assert granted.status_code == 201
    assert granted.json()["role"] == "reviewer"

    listing = client.get("/jurisdiction/governance/roles", headers=admin)
    assert listing.status_code == 200
    assert any(item["user_id"] == reviewer_id for item in listing.json()["roles"])

    revoked = client.delete(f"/jurisdiction/governance/roles/{reviewer_id}", headers=admin)
    assert revoked.status_code == 200
    assert revoked.json()["revoked"] is True
    assert any(item["payload"]["action"] == "role_revoked"
               for item in client.app.state.kernel.list_audit(100)
               if item["action"] == "jurisdiction_global_role.changed")
