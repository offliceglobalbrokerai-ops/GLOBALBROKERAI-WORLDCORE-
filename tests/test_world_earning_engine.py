from fastapi.testclient import TestClient
from worldcore.app import create_app

def _account(client, email):
    password = "test-password-long-enough"
    assert client.post("/auth/register", json={"email": email, "display_name": "Test User", "password": password}).status_code == 201
    response = client.post("/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200
    return response.json()["access_token"]

def test_earning_endpoints_require_account_session(tmp_path):
    with TestClient(create_app(tmp_path / "earning-auth.sqlite3")) as client:
        assert client.get("/hub/earning/dashboard").status_code == 401

def test_opportunity_skill_microbusiness_and_dashboard(tmp_path):
    with TestClient(create_app(tmp_path / "earning-flow.sqlite3")) as client:
        token = _account(client, "earning-user@example.test")
        headers = {"Authorization": f"Bearer {token}"}
        opportunity = client.post("/hub/earning/opportunities", headers=headers, json={
            "title": "Build a business website",
            "description": "A local business needs a responsive website and contact form.",
            "category": "web-development", "country_code": "cz", "language": "cs",
            "budget_amount": 500, "currency": "eur"})
        assert opportunity.status_code == 201
        assert opportunity.json()["country_code"] == "CZ"
        listed = client.get("/hub/earning/opportunities?country_code=CZ", headers=headers)
        assert listed.status_code == 200
        assert listed.json()["items"][0]["opportunity_id"] == opportunity.json()["opportunity_id"]
        evidence = client.post("/hub/earning/skills/evidence", headers=headers, json={
            "skill_name": "HTML and CSS", "evidence_type": "portfolio",
            "description": "Responsive sample website"})
        assert evidence.status_code == 201
        assert evidence.json()["verification_status"] == "unverified"
        business = client.post("/hub/earning/microbusinesses", headers=headers, json={
            "name": "My Web Studio", "category": "web-development",
            "description": "Small business website creation service.",
            "country_code": "CZ", "currency": "EUR"})
        assert business.status_code == 201
        dashboard = client.get("/hub/earning/dashboard", headers=headers).json()
        assert dashboard["skill_evidence_count"] == 1
        assert dashboard["microbusiness_count"] == 1
        assert dashboard["published_opportunity_count"] == 1
        assert dashboard["income_guaranteed"] is False

def test_fee_quote_is_estimate_only():
    with TestClient(create_app()) as client:
        response = client.get("/hub/earning/fee-quote?amount=100&currency=EUR")
        assert response.status_code == 200
        assert response.json()["platform_fee"] == 5
        assert response.json()["provider_net_estimate"] == 95
        assert response.json()["is_payment"] is False
