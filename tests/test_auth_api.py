"""Public account API tests with session-scoped authorization."""
from fastapi.testclient import TestClient
from worldcore.app import create_app

def test_register_login_profile_and_logout_flow(tmp_path,monkeypatch):
    monkeypatch.setenv("WORLDCORE_API_TOKEN","operator-secret-that-is-long-enough-123456")
    client=TestClient(create_app(tmp_path/"auth-api.sqlite3"))
    created=client.post("/auth/register",json={
        "email":"person@example.com","display_name":"Person","password":"a-long-secure-password"
    })
    assert created.status_code==201
    assert "password_hash" not in created.json()
    login=client.post("/auth/login",json={"email":"PERSON@example.com","password":"a-long-secure-password"})
    assert login.status_code==200
    token=login.json()["access_token"]
    headers={"Authorization":f"Bearer {token}"}
    assert client.get("/auth/me",headers=headers).json()["email"]=="person@example.com"
    updated=client.patch("/auth/profile",headers=headers,json={"display_name":"Updated"})
    assert updated.status_code==200 and updated.json()["display_name"]=="Updated"
    assert client.post("/auth/logout",headers=headers).json()=={"logged_out":True}
    assert client.get("/auth/me",headers=headers).status_code==401

def test_auth_api_rejects_bad_credentials_and_missing_session(tmp_path):
    client=TestClient(create_app(tmp_path/"auth-api.sqlite3"))
    client.post("/auth/register",json={
        "email":"person@example.com","display_name":"Person","password":"a-long-secure-password"
    })
    assert client.post("/auth/login",json={"email":"person@example.com","password":"wrong-password"}).status_code==401
    assert client.get("/auth/me").status_code==401

def test_auth_registration_validates_payload(tmp_path):
    client=TestClient(create_app(tmp_path/"auth-api.sqlite3"))
    assert client.post("/auth/register",json={
        "email":"invalid","display_name":"Person","password":"a-long-secure-password"
    }).status_code==422

def test_duplicate_registration_returns_conflict(tmp_path):
    client=TestClient(create_app(tmp_path/"auth-api.sqlite3"))
    payload={"email":"person@example.com","display_name":"Person","password":"a-long-secure-password"}
    assert client.post("/auth/register",json=payload).status_code==201
    assert client.post("/auth/register",json=payload).status_code==409

def _authenticated_test_client(tmp_path):
    app = create_app(tmp_path / "workflow-approval-api.sqlite3")
    client = TestClient(app)
    created = client.post("/auth/register", json={
        "email": "workflow-owner@example.com",
        "display_name": "Workflow Owner",
        "password": "a-long-secure-password",
    })
    assert created.status_code == 201
    login = client.post("/auth/login", json={
        "email": "workflow-owner@example.com",
        "password": "a-long-secure-password",
    })
    assert login.status_code == 200
    token = login.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    profile = client.get("/auth/me", headers=headers)
    assert profile.status_code == 200
    return app, client, headers, str(profile.json()["user_id"])


def test_omega_workflow_approval_uses_authenticated_actor_not_request_body(tmp_path):
    app, client, headers, user_id = _authenticated_test_client(tmp_path)
    observed = {}

    def approve(workflow_id, approved_by, tenant_id=None):
        observed.update({
            "workflow_id": workflow_id,
            "approved_by": approved_by,
            "tenant_id": tenant_id,
        })
        return {"workflow_id": workflow_id, "approved_by": approved_by}

    app.state.omega.approve_agent_workflow = approve
    response = client.post(
        "/omega/workflows/wf-approval/approve",
        headers=headers,
        json={"approved_by": "forged-client-actor"},
    )
    assert response.status_code == 200
    assert observed == {
        "workflow_id": "wf-approval",
        "approved_by": user_id,
        "tenant_id": user_id,
    }


def test_async_ai_workflow_approval_uses_authenticated_actor_and_tenant(tmp_path):
    app, client, headers, user_id = _authenticated_test_client(tmp_path)
    observed = {}

    async def execute_async(subfunction_id, *, action, payload=None):
        observed.update({
            "subfunction_id": subfunction_id,
            "action": action,
            "payload": dict(payload or {}),
        })
        return {"accepted": True}

    app.state.ai_central_coordination.execute_async = execute_async
    response = client.post(
        "/ai/orchestrator/subfunctions/001.401/execute-async",
        headers=headers,
        json={
            "action": "approve",
            "payload": {
                "workflow_id": "wf-approval",
                "tenant_id": "forged-tenant",
                "approved_by": "forged-client-actor",
            },
        },
    )
    assert response.status_code == 200
    assert observed["payload"]["tenant_id"] == user_id
    assert observed["payload"]["approved_by"] == user_id



def test_global_omega_and_kernel_admin_fail_closed_without_admin_token(tmp_path, monkeypatch):
    monkeypatch.delenv("WORLDCORE_API_TOKEN", raising=False)
    monkeypatch.delenv("WORLDCORE_READ_TOKEN", raising=False)
    client = TestClient(create_app(tmp_path / "admin-closed.sqlite3"))

    assert client.get("/kernel/config").status_code == 503
    assert client.get("/omega/context/decisions").status_code == 503
    assert client.post(
        "/omega/context/decisions",
        json={"subject": "x", "decision": "y"},
    ).status_code == 503


def test_global_omega_and_kernel_admin_accept_configured_admin_token(tmp_path, monkeypatch):
    admin_token = "worldcore-admin-test-token-long-enough"
    monkeypatch.setenv("WORLDCORE_API_TOKEN", admin_token)
    monkeypatch.delenv("WORLDCORE_READ_TOKEN", raising=False)
    client = TestClient(create_app(tmp_path / "admin-token.sqlite3"))
    headers = {"Authorization": f"Bearer {admin_token}"}

    assert client.get("/kernel/config", headers=headers).status_code == 200
    assert client.get("/omega/context/decisions", headers=headers).status_code == 200
    assert client.get("/kernel/config").status_code == 401

    client.post("/auth/register", json={
        "email": "ordinary@example.com",
        "display_name": "Ordinary",
        "password": "a-long-secure-password",
    })
    account_login = client.post("/auth/login", json={
        "email": "ordinary@example.com",
        "password": "a-long-secure-password",
    })
    account_headers = {
        "Authorization": f"Bearer {account_login.json()['access_token']}"
    }
    assert client.get("/kernel/config", headers=account_headers).status_code == 401
