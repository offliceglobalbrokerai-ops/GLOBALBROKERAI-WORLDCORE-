from fastapi.testclient import TestClient

from worldcore.app import create_app


def account(client: TestClient) -> dict[str, str]:
    email = "intelligence-api@example.com"
    created = client.post("/auth/register", json={
        "email": email, "display_name": "Intelligence API",
        "password": "secure-password-long-123",
    })
    assert created.status_code == 201
    login = client.post("/auth/login", json={
        "email": email, "password": "secure-password-long-123",
    })
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def test_intelligence_data_discovery_graph_and_matching_api(tmp_path):
    client = TestClient(create_app(tmp_path / "intelligence.sqlite"))
    headers = account(client)
    first = client.post("/intelligence/records", headers=headers, json={
        "kind": "company", "name": "Northstar Robotics",
        "attributes": {"tags": ["robotics", "automation"]}, "source": "manual"
    })
    second = client.post("/intelligence/records", headers=headers, json={
        "kind": "supplier", "name": "Motion Parts",
        "attributes": {"tags": ["robotics", "components"]}, "source": "catalogue"
    })
    assert first.status_code == 201 and second.status_code == 201
    first_id, second_id = first.json()["record_id"], second.json()["record_id"]
    assert client.get("/intelligence/discover?q=Northstar", headers=headers).json()["results"][0]["record_id"] == first_id
    assert client.get(f"/intelligence/match/{first_id}", headers=headers).json()["matches"][0]["record"]["record_id"] == second_id
    linked = client.post("/intelligence/graph/links", headers=headers, json={
        "source_id": first_id, "target_id": second_id, "relation": "sources_parts_from"
    })
    assert linked.status_code == 201
    assert len(client.get(f"/intelligence/graph/links?record_id={first_id}", headers=headers).json()["links"]) == 1


def test_agent_registry_approval_and_monitoring_api(tmp_path):
    client = TestClient(create_app(tmp_path / "intelligence.sqlite"))
    headers = account(client)
    user_id = client.get("/auth/me", headers=headers).json()["user_id"]
    agent = client.post("/intelligence/agents", headers=headers, json={
        "agent_id": "market-watch", "name": "Market Watch",
        "purpose": "Track signals", "capabilities": ["monitor"]
    })
    assert agent.status_code == 201
    assert agent.json()["enabled"] is False
    assert client.post("/intelligence/agents/market-watch/enable", headers=headers).json()["enabled"] is True

    approval = client.post("/intelligence/approvals", headers=headers, json={
        "action": "publish_listing", "payload": {"listing_id": "L-1"},
        "requested_by": "untrusted-client-value"
    })
    assert approval.status_code == 201
    approval_id = approval.json()["approval_id"]
    assert approval.json()["requested_by"] == user_id
    decision = client.post(f"/intelligence/approvals/{approval_id}/decision", headers=headers, json={
        "decision": "approved", "decided_by": "untrusted-client-value", "note": "Reviewed"
    })
    assert decision.status_code == 200
    assert decision.json()["status"] == "approved"
    assert decision.json()["decided_by"] == user_id
    assert client.post(f"/intelligence/approvals/{approval_id}/decision", headers=headers, json={
        "decision": "rejected", "decided_by": "admin"
    }).status_code == 409

    event = client.post("/intelligence/events", headers=headers, json={
        "event_type": "tender.discovered", "subject": "tender:42",
        "details": {"region": "EU"}
    })
    assert event.status_code == 201
    assert client.get("/intelligence/events", headers=headers).json()["events"][0]["event_id"] == event.json()["event_id"]


def test_intelligence_api_validation_and_missing_entities(tmp_path):
    client = TestClient(create_app(tmp_path / "intelligence.sqlite"))
    headers = account(client)
    assert client.post("/intelligence/records", headers=headers, json={
        "kind": "unknown", "name": "Invalid"
    }).status_code == 422
    assert client.get("/intelligence/match/missing", headers=headers).status_code == 404
    assert client.get("/intelligence/discover?q=", headers=headers).status_code == 422
    assert client.post("/intelligence/graph/links", headers=headers, json={
        "source_id": "missing-a", "target_id": "missing-b", "relation": "related"
    }).status_code == 404


def test_intelligence_api_rejects_anonymous_requests(tmp_path):
    client = TestClient(create_app(tmp_path / "intelligence.sqlite"))
    assert client.get("/intelligence/records").status_code == 401
    assert client.post("/intelligence/records", json={
        "kind": "company", "name": "Anonymous"
    }).status_code == 401
    assert client.get("/intelligence/approvals").status_code == 401
