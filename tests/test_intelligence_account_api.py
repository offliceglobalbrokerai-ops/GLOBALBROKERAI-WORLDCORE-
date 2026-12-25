from fastapi.testclient import TestClient

from worldcore.app import create_app


def account(client: TestClient, email: str) -> dict[str, str]:
    created = client.post("/auth/register", json={
        "email": email,
        "display_name": email.split("@", 1)[0],
        "password": "secure-password-long-123",
    })
    assert created.status_code == 201
    login = client.post("/auth/login", json={
        "email": email,
        "password": "secure-password-long-123",
    })
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def test_intelligence_api_requires_account_session(tmp_path):
    client = TestClient(create_app(tmp_path / "intelligence-auth.sqlite"))
    assert client.get("/intelligence/records").status_code == 401
    assert client.post("/intelligence/records", json={
        "kind": "company", "name": "No Session"
    }).status_code == 401
    assert client.get("/intelligence/agents").status_code == 401
    assert client.post("/intelligence/events", json={
        "event_type": "test", "subject": "test"
    }).status_code == 401


def test_personal_records_graph_discovery_and_matching_are_isolated(tmp_path):
    client = TestClient(create_app(tmp_path / "intelligence-records.sqlite"))
    first = account(client, "first@example.com")
    second = account(client, "second@example.com")

    company = client.post("/intelligence/records", headers=first, json={
        "kind": "company", "name": "Northstar Robotics",
        "attributes": {"tags": ["robotics", "eu"]},
    })
    supplier = client.post("/intelligence/records", headers=first, json={
        "kind": "supplier", "name": "Parts Partner",
        "attributes": {"tags": ["robotics", "components"]},
    })
    assert company.status_code == supplier.status_code == 201
    company_id = company.json()["record_id"]
    own_record = client.get(f"/intelligence/records/{company_id}", headers=first)
    assert own_record.status_code == 200
    assert own_record.json()["name"] == "Northstar Robotics"
    supplier_id = supplier.json()["record_id"]

    link = client.post("/intelligence/graph/links", headers=first, json={
        "source_id": company_id, "target_id": supplier_id, "relation": "buys_from",
    })
    assert link.status_code == 201
    assert len(client.get("/intelligence/graph/links", headers=first).json()["links"]) == 1
    assert client.get("/intelligence/discover?q=Northstar", headers=first).json()["results"][0]["record_id"] == company_id
    assert client.get(f"/intelligence/match/{company_id}", headers=first).json()["matches"][0]["record"]["record_id"] == supplier_id

    assert client.get("/intelligence/records", headers=second).json()["records"] == []
    assert client.get(f"/intelligence/records/{company_id}", headers=second).status_code == 404
    assert client.get("/intelligence/graph/links", headers=second).json()["links"] == []
    assert client.get(f"/intelligence/match/{company_id}", headers=second).status_code == 404
    assert client.post("/intelligence/graph/links", headers=second, json={
        "source_id": company_id, "target_id": supplier_id, "relation": "cross_account",
    }).status_code == 404


def test_personal_agents_approvals_and_audit_events_are_isolated(tmp_path):
    client = TestClient(create_app(tmp_path / "intelligence-ops.sqlite"))
    first = account(client, "operator@example.com")
    second = account(client, "observer@example.com")

    agent = client.post("/intelligence/agents", headers=first, json={
        "agent_id": "research", "name": "Research Agent",
        "purpose": "Metadata-only research agent", "capabilities": ["search"],
    })
    assert agent.status_code == 201
    assert agent.json()["enabled"] is False
    enabled = client.post("/intelligence/agents/research/enable", headers=first)
    assert enabled.status_code == 200 and enabled.json()["enabled"] is True
    assert client.get("/intelligence/agents", headers=second).json()["agents"] == []
    assert client.post("/intelligence/agents/research/disable", headers=second).status_code == 404

    approval = client.post("/intelligence/approvals", headers=first, json={
        "action": "publish_offer", "payload": {"offer_id": "offer-1"},
        "requested_by": "client-supplied-value",
    })
    assert approval.status_code == 201
    approval_id = approval.json()["approval_id"]
    owner_user_id = client.get("/auth/me", headers=first).json()["user_id"]
    assert approval.json()["requested_by"] == owner_user_id
    assert client.get("/intelligence/approvals", headers=second).json()["approvals"] == []
    assert client.post(f"/intelligence/approvals/{approval_id}/decision", headers=second, json={
        "decision": "approved", "decided_by": "attacker",
    }).status_code == 404
    decision = client.post(f"/intelligence/approvals/{approval_id}/decision", headers=first, json={
        "decision": "approved", "decided_by": "client-supplied-value", "note": "Reviewed",
    })
    assert decision.status_code == 200
    assert decision.json()["status"] == "approved"
    assert decision.json()["decided_by"] == owner_user_id

    event = client.post("/intelligence/events", headers=first, json={
        "event_type": "market.signal", "subject": "company:northstar",
        "details": {"score": 0.9},
    })
    assert event.status_code == 201
    assert len(client.get("/intelligence/events", headers=first).json()["events"]) == 1
    assert client.get("/intelligence/events", headers=second).json()["events"] == []

def test_intelligence_account_session_works_when_operator_token_is_configured(tmp_path, monkeypatch):
    monkeypatch.setenv("WORLDCORE_API_TOKEN", "operator-secret-that-is-long-enough-123456")
    client = TestClient(create_app(tmp_path / "intelligence-token.sqlite"))
    headers = account(client, "token-account@example.com")
    created = client.post("/intelligence/records", headers=headers, json={
        "kind": "company", "name": "Token-Compatible Account",
    })
    assert created.status_code == 201
    assert client.get("/intelligence/records", headers=headers).status_code == 200

def test_intelligence_api_accepts_httponly_browser_session_cookie(tmp_path):
    client = TestClient(create_app(tmp_path / "intelligence-cookie.sqlite"))
    registered = client.post("/auth/register", json={
        "email": "browser-intelligence@example.com",
        "display_name": "Browser Intelligence",
        "password": "secure-password-long-123",
    })
    assert registered.status_code == 201
    login = client.post("/auth/login", json={
        "email": "browser-intelligence@example.com",
        "password": "secure-password-long-123",
    })
    assert login.status_code == 200
    assert login.cookies.get("worldcore_session")
    response = client.post("/intelligence/records", json={
        "kind": "company", "name": "Cookie Session Record",
    })
    assert response.status_code == 201
    assert client.get("/intelligence/records").status_code == 200

