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

def test_opportunity_skill_microbusiness_and_dashboard(tmp_path, monkeypatch):
    with TestClient(create_app(tmp_path / "earning-flow.sqlite3")) as client:
        token = _account(client, "earning-user@example.test")
        headers = {"Authorization": f"Bearer {token}"}
        opportunity = client.post("/hub/earning/opportunities", headers=headers, json={
            "title": "Build a business website",
            "description": "A local business needs a responsive website and contact form.",
            "category": "web-development", "country_code": "cz", "language": "cs",
            "budget_amount": 500, "currency": "eur", "source_type": "verified_partner"})
        assert opportunity.status_code == 201
        assert opportunity.json()["country_code"] == "CZ"
        assert opportunity.json()["status"] == "pending_review"
        assert opportunity.json()["source_type"] == "user_demand"
        owner = client.app.state.auth_service.authenticate(token)
        monkeypatch.setenv("WORLDCORE_EARNING_REVIEWER_IDS", str(owner["user_id"]))
        self_approval = client.post(
            f"/hub/earning/review/opportunities/{opportunity.json()['opportunity_id']}/decision",
            headers=headers, json={"decision": "approved"}
        )
        assert self_approval.status_code == 403
        reviewer_token = _account(client, "earning-reviewer@example.test")
        reviewer = client.app.state.auth_service.authenticate(reviewer_token)
        reviewer_headers = {"Authorization": f"Bearer {reviewer_token}"}
        monkeypatch.setenv("WORLDCORE_EARNING_REVIEWER_IDS", str(reviewer["user_id"]))
        queue = client.get("/hub/earning/review/queue", headers=reviewer_headers)
        assert queue.status_code == 200
        assert queue.json()["opportunities"][0]["opportunity_id"] == opportunity.json()["opportunity_id"]
        approved = client.post(
            f"/hub/earning/review/opportunities/{opportunity.json()['opportunity_id']}/decision",
            headers=reviewer_headers, json={"decision": "approved", "note": "Demand reviewed"}
        )
        assert approved.status_code == 200
        assert approved.json()["visible_in_radar"] is True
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


def test_fee_quote_respects_zero_and_three_decimal_currencies():
    with TestClient(create_app()) as client:
        jpy = client.get("/hub/earning/fee-quote?amount=1000&currency=JPY")
        assert jpy.status_code == 200
        assert jpy.json()["currency_minor_unit_exponent"] == 0
        assert jpy.json()["platform_fee"] == 50
        assert jpy.json()["provider_net_estimate"] == 950

        bhd = client.get("/hub/earning/fee-quote?amount=100.123&currency=BHD")
        assert bhd.status_code == 200
        assert bhd.json()["currency_minor_unit_exponent"] == 3
        assert bhd.json()["platform_fee"] == 5.006
        assert bhd.json()["provider_net_estimate"] == 95.117

        invalid = client.get("/hub/earning/fee-quote?amount=100&currency=12$")
        assert invalid.status_code == 422


def test_opportunity_owner_status_and_withdrawal_are_scoped(tmp_path):
    with TestClient(create_app(tmp_path / "opportunity-owner.sqlite3")) as client:
        owner_token = _account(client, "opportunity-owner@example.test")
        other_token = _account(client, "opportunity-other@example.test")
        owner_headers = {"Authorization": f"Bearer {owner_token}"}
        other_headers = {"Authorization": f"Bearer {other_token}"}
        created = client.post(
            "/hub/earning/opportunities", headers=owner_headers,
            json={"title": "Design a product landing page",
                  "description": "Create a responsive product landing page for a small business.",
                  "category": "web-design", "country_code": "CZ"}
        )
        opportunity_id = created.json()["opportunity_id"]
        own = client.get("/hub/earning/opportunities/me", headers=owner_headers)
        assert own.status_code == 200
        assert own.json()["items"][0]["status"] == "pending_review"
        denied = client.post(
            f"/hub/earning/opportunities/{opportunity_id}/withdraw", headers=other_headers
        )
        assert denied.status_code == 404
        withdrawn = client.post(
            f"/hub/earning/opportunities/{opportunity_id}/withdraw", headers=owner_headers
        )
        assert withdrawn.status_code == 200
        assert withdrawn.json()["status"] == "withdrawn"
        assert client.get("/hub/earning/opportunities?country_code=CZ", headers=owner_headers).json()["items"] == []


def test_microbusiness_draft_edit_is_owner_scoped_and_locked_after_review(tmp_path):
    with TestClient(create_app(tmp_path / "business-edit.sqlite3")) as client:
        owner_token = _account(client, "business-edit-owner@example.test")
        other_token = _account(client, "business-edit-other@example.test")
        owner_headers = {"Authorization": f"Bearer {owner_token}"}
        other_headers = {"Authorization": f"Bearer {other_token}"}
        payload = {
            "name": "First Studio", "category": "design",
            "description": "A small independent design service for local businesses.",
            "country_code": "CZ", "currency": "EUR"
        }
        created = client.post("/hub/earning/microbusinesses", headers=owner_headers, json=payload)
        business_id = created.json()["business_id"]
        updated_payload = {**payload, "name": "Updated Studio", "currency": "CZK"}
        denied = client.put(
            f"/hub/earning/microbusinesses/{business_id}", headers=other_headers,
            json=updated_payload
        )
        assert denied.status_code == 404
        updated = client.put(
            f"/hub/earning/microbusinesses/{business_id}", headers=owner_headers,
            json=updated_payload
        )
        assert updated.status_code == 200
        assert updated.json()["name"] == "Updated Studio"
        assert updated.json()["currency"] == "CZK"
        submitted = client.post(
            f"/hub/earning/microbusinesses/{business_id}/request-publication",
            headers=owner_headers
        )
        assert submitted.status_code == 200
        locked = client.put(
            f"/hub/earning/microbusinesses/{business_id}", headers=owner_headers,
            json={**updated_payload, "name": "Too Late Studio"}
        )
        assert locked.status_code == 409


def test_public_business_inquiries_are_scoped_and_owner_replied(tmp_path, monkeypatch):
    with TestClient(create_app(tmp_path / "business-inquiries.sqlite3")) as client:
        owner_token = _account(client, "inquiry-owner@example.test")
        requester_token = _account(client, "inquiry-requester@example.test")
        other_token = _account(client, "inquiry-other@example.test")
        reviewer_token = _account(client, "inquiry-reviewer@example.test")
        owner_headers = {"Authorization": f"Bearer {owner_token}"}
        requester_headers = {"Authorization": f"Bearer {requester_token}"}
        other_headers = {"Authorization": f"Bearer {other_token}"}
        reviewer_headers = {"Authorization": f"Bearer {reviewer_token}"}
        business = client.post(
            "/hub/earning/microbusinesses", headers=owner_headers,
            json={"name": "Inquiry Studio", "category": "design",
                  "description": "A small design service open to new customer inquiries.",
                  "country_code": "CZ", "currency": "EUR"}
        ).json()
        client.post(
            f"/hub/earning/microbusinesses/{business['business_id']}/request-publication",
            headers=owner_headers
        )
        reviewer = client.app.state.auth_service.authenticate(reviewer_token)
        monkeypatch.setenv("WORLDCORE_EARNING_REVIEWER_IDS", str(reviewer["user_id"]))
        approved = client.post(
            f"/hub/earning/review/businesses/{business['business_id']}/decision",
            headers=reviewer_headers, json={"decision": "approved"}
        )
        assert approved.status_code == 200
        own_inquiry = client.post(
            f"/hub/earning/microbusinesses/public/{business['business_id']}/inquiries",
            headers=owner_headers, json={"message": "I want to contact my own listing."}
        )
        assert own_inquiry.status_code == 409
        inquiry = client.post(
            f"/hub/earning/microbusinesses/public/{business['business_id']}/inquiries",
            headers=requester_headers, json={"message": "Please send details about your design service."}
        )
        assert inquiry.status_code == 201
        inquiry_id = inquiry.json()["inquiry_id"]
        owner_notifications = client.get("/hub/earning/notifications/me", headers=owner_headers)
        assert owner_notifications.status_code == 200
        assert owner_notifications.json()["unread_count"] == 1
        notification_id = owner_notifications.json()["items"][0]["notification_id"]
        wrong_owner_read = client.post(
            f"/hub/earning/notifications/{notification_id}/read", headers=other_headers
        )
        assert wrong_owner_read.status_code == 404
        marked = client.post(
            f"/hub/earning/notifications/{notification_id}/read", headers=owner_headers
        )
        assert marked.status_code == 200
        assert client.get("/hub/earning/notifications/me", headers=owner_headers).json()["unread_count"] == 0
        inbox = client.get("/hub/earning/microbusinesses/inquiries/me", headers=owner_headers)
        assert inbox.status_code == 200
        assert inbox.json()["items"][0]["inquiry_id"] == inquiry_id
        denied = client.post(
            f"/hub/earning/microbusinesses/inquiries/{inquiry_id}/reply",
            headers=other_headers, json={"message": "Unauthorized reply"}
        )
        assert denied.status_code == 404
        reply = client.post(
            f"/hub/earning/microbusinesses/inquiries/{inquiry_id}/reply",
            headers=owner_headers, json={"message": "Thank you. I will send the project brief."}
        )
        assert reply.status_code == 200
        assert reply.json()["status"] == "replied"
        sent = client.get("/hub/earning/microbusinesses/inquiries/sent", headers=requester_headers)
        assert sent.status_code == 200
        assert sent.json()["items"][0]["reply"] == "Thank you. I will send the project brief."
        requester_notifications = client.get("/hub/earning/notifications/me", headers=requester_headers)
        assert requester_notifications.json()["unread_count"] == 1
        assert requester_notifications.json()["items"][0]["notification_type"] == "business_inquiry_reply"
        duplicate = client.post(
            f"/hub/earning/microbusinesses/inquiries/{inquiry_id}/reply",
            headers=owner_headers, json={"message": "A second reply"}
        )
        assert duplicate.status_code == 404


def test_personal_data_export_is_authenticated_and_account_scoped(tmp_path):
    with TestClient(create_app(tmp_path / "earning-export.sqlite3")) as client:
        first_token = _account(client, "export-one@example.test")
        second_token = _account(client, "export-two@example.test")
        first_headers = {"Authorization": f"Bearer {first_token}"}
        second_headers = {"Authorization": f"Bearer {second_token}"}

        first_opportunity = client.post("/hub/earning/opportunities", headers=first_headers, json={
            "title": "Export account opportunity",
            "description": "A private opportunity belonging to the first account.",
            "category": "research", "country_code": "CZ", "language": "cs"
        })
        second_opportunity = client.post("/hub/earning/opportunities", headers=second_headers, json={
            "title": "Other account opportunity",
            "description": "A private opportunity belonging to the second account.",
            "category": "research", "country_code": "CZ", "language": "cs"
        })
        assert first_opportunity.status_code == 201
        assert second_opportunity.status_code == 201
        client.post("/hub/earning/skills/evidence", headers=first_headers, json={
            "skill_name": "Data analysis", "evidence_type": "project",
            "description": "A private sample project."
        })

        assert client.get("/hub/earning/data-export").status_code == 401
        exported = client.get("/hub/earning/data-export", headers=first_headers)
        assert exported.status_code == 200
        payload = exported.json()
        assert payload["export_version"] == 1
        assert payload["deletion_supported"] is False
        assert payload["record_counts"]["opportunities"] == 1
        assert payload["categories"]["opportunities"][0]["opportunity_id"] == first_opportunity.json()["opportunity_id"]
        assert payload["record_counts"]["skill_evidence"] == 1
        assert payload["categories"]["skill_evidence"][0]["skill_name"] == "Data analysis"
        assert second_opportunity.json()["opportunity_id"] not in {
            item["opportunity_id"] for item in payload["categories"]["opportunities"]
        }
