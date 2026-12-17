"""Authenticated organization HTTP API tests."""
from fastapi.testclient import TestClient
from worldcore.app import create_app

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
