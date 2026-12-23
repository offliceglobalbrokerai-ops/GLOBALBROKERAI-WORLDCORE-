"""Authenticated organization HTTP API tests."""
from fastapi.testclient import TestClient
from worldcore.app import create_app
from worldcore.plugins.sandbox import SandboxExecutionError

def account(client,email,name):
    client.post("/auth/register",json={"email":email,"display_name":name,"password":"secure-password-long-123"})
    login=client.post("/auth/login",json={"email":email,"password":"secure-password-long-123"})
    return {"Authorization":"Bearer "+login.json()["access_token"]}

def test_organization_create_invite_accept_and_member_access(tmp_path):
    client=TestClient(create_app(tmp_path/"org-api.sqlite3"))
    owner=account(client,"owner@example.com","Owner")
    member=account(client,"member@example.com","Member")
    created=client.post("/organizations",headers=owner,json={"name":"Acme"})
    assert created.status_code==201
    org_id=created.json()["organization_id"]
    assert client.get("/organizations",headers=owner).json()["organizations"][0]["organization_id"]==org_id
    invite=client.post(f"/organizations/{org_id}/invitations",headers=owner,
                       json={"email":"member@example.com","role":"viewer"})
    assert invite.status_code==201
    accepted=client.post("/organizations/invitations/accept",headers=member,
                         json={"token":invite.json()["invitation_token"]})
    assert accepted.status_code==200
    assert client.get(f"/organizations/{org_id}/members",headers=member).status_code==200
    assert client.get(f"/organizations/{org_id}/audit",headers=member).status_code==403

def test_organization_endpoints_require_account_session(tmp_path):
    client=TestClient(create_app(tmp_path/"org-api.sqlite3"))
    assert client.get("/organizations").status_code==401
    assert client.post("/organizations",json={"name":"No session"}).status_code==401


def test_tenant_plugin_revoke_requires_org_admin_and_uses_session_actor(tmp_path):
    app = create_app(tmp_path / "tenant-plugin-api.sqlite3")
    client = TestClient(app)
    owner = account(client, "plugin-owner@example.com", "Plugin Owner")
    outsider = account(client, "plugin-outsider@example.com", "Outsider")
    created = client.post("/organizations", headers=owner, json={"name": "Plugin Org"})
    assert created.status_code == 201
    organization_id = created.json()["organization_id"]

    registered = client.post(
        f"/organizations/{organization_id}/plugins",
        headers=owner,
        json={
            "plugin_id": "reports.export",
            "version": "1.0.0",
            "description": "Reports export",
            "permissions": ["reports.read"],
        },
    )
    assert registered.status_code == 201
    granted = client.post(
        f"/organizations/{organization_id}/plugins/reports.export/permissions/grant",
        headers=owner,
        json={"permission": "reports.read"},
    )
    assert granted.status_code == 200
    assert granted.json()["granted_permissions"] == ["reports.read"]

    denied = client.post(
        f"/organizations/{organization_id}/plugins/reports.export/permissions/revoke",
        headers=outsider,
        json={"permission": "reports.read"},
    )
    assert denied.status_code == 403
    assert app.state.tenant_plugin_store.get(
        organization_id, "reports.export"
    )["granted_permissions"] == ["reports.read"]

    revoked = client.post(
        f"/organizations/{organization_id}/plugins/reports.export/permissions/revoke",
        headers=owner,
        json={"permission": "reports.read"},
    )
    assert revoked.status_code == 200
    assert revoked.json()["granted_permissions"] == []
    token = owner["Authorization"].split(" ", 1)[1]
    actor = app.state.auth_service.authenticate(token)
    events = app.state.tenant_plugin_store.list_audit(organization_id)
    revoke_events = [event for event in events if event["action"] == "permission_revoked"]
    assert len(revoke_events) == 1
    assert revoke_events[0]["actor_id"] == actor["user_id"]


def test_revoke_api_reports_unconfirmed_process_termination_as_503(tmp_path, monkeypatch):
    app = create_app(tmp_path / "tenant-plugin-revoke-failure.sqlite3")
    client = TestClient(app)
    owner = account(client, "revoke-owner@example.com", "Revoke Owner")
    created = client.post("/organizations", headers=owner, json={"name": "Revoke Org"})
    organization_id = created.json()["organization_id"]
    registered = client.post(
        f"/organizations/{organization_id}/plugins",
        headers=owner,
        json={
            "plugin_id": "reports.export",
            "version": "1.0.0",
            "description": "Reports export",
            "permissions": ["reports.read"],
        },
    )
    assert registered.status_code == 201
    granted = client.post(
        f"/organizations/{organization_id}/plugins/reports.export/permissions/grant",
        headers=owner,
        json={"permission": "reports.read"},
    )
    assert granted.status_code == 200

    def fail_termination(tenant_id, plugin_id):
        raise SandboxExecutionError("simulated termination failure")

    monkeypatch.setattr(
        app.state.plugin_process_supervisor, "terminate_plugin", fail_termination
    )
    response = client.post(
        f"/organizations/{organization_id}/plugins/reports.export/permissions/revoke",
        headers=owner,
        json={"permission": "reports.read"},
    )
    assert response.status_code == 503
    assert "termination could not be confirmed" in response.json()["detail"]
    assert app.state.tenant_plugin_store.get(
        organization_id, "reports.export"
    )["granted_permissions"] == []
