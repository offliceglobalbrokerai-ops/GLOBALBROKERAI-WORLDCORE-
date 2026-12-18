from fastapi.testclient import TestClient

from worldcore.app import create_app


def _login(client, email):
    password = "test-password-long-enough"
    registered = client.post("/auth/register", json={
        "email": email, "display_name": "Marketplace User", "password": password
    })
    assert registered.status_code == 201
    logged_in = client.post("/auth/login", json={"email": email, "password": password})
    assert logged_in.status_code == 200
    return logged_in.json()["access_token"]


def _create_order(client, buyer_headers, provider_headers):
    listing = client.post("/hub/listings", headers=provider_headers, json={
        "title": "Responsive business website",
        "description": "A responsive website package for a small local business.",
        "category": "web-development", "price_amount": 400,
        "currency": "EUR", "delivery_days": 10
    })
    assert listing.status_code == 201
    demand = client.post("/hub/demands", headers=buyer_headers, json={
        "title": "Need a business website",
        "description": "A small business needs a responsive website and contact form.",
        "category": "web-development", "budget_amount": 500, "currency": "EUR"
    })
    assert demand.status_code == 201
    quote = client.post(
        f"/hub/demands/{demand.json()['demand_id']}/quotes?listing_id={listing.json()['listing_id']}",
        headers=provider_headers,
        json={"amount": 400, "currency": "EUR", "delivery_days": 10,
              "message": "I can deliver the agreed responsive website package."}
    )
    assert quote.status_code == 201
    order = client.post(
        f"/hub/quotes/{quote.json()['quote_id']}/accept", headers=buyer_headers
    )
    assert order.status_code == 201
    return order.json()


def test_order_lifecycle_and_participant_messages(tmp_path):
    with TestClient(create_app(tmp_path / "work-flow.sqlite3")) as client:
        buyer = {"Authorization": f"Bearer {_login(client, 'buyer@example.test')}"}
        provider = {"Authorization": f"Bearer {_login(client, 'provider@example.test')}"}
        order = _create_order(client, buyer, provider)
        order_id = order["order_id"]

        forbidden = client.post(
            f"/hub/orders/{order_id}/status", headers=buyer,
            json={"status": "in_progress"}
        )
        assert forbidden.status_code == 403

        started = client.post(
            f"/hub/orders/{order_id}/status", headers=provider,
            json={"status": "in_progress"}
        )
        assert started.status_code == 200
        buyer_notifications = client.get("/hub/earning/notifications/me", headers=buyer)
        assert buyer_notifications.status_code == 200
        assert buyer_notifications.json()["unread_count"] == 1
        assert any(item["notification_type"] == "marketplace_order" for item in buyer_notifications.json()["items"])
        delivered = client.post(
            f"/hub/orders/{order_id}/status", headers=provider,
            json={"status": "delivered"}
        )
        assert delivered.status_code == 200

        message = client.post(
            f"/hub/orders/{order_id}/messages", headers=provider,
            json={"message": "The first delivery is ready for your review."}
        )
        assert message.status_code == 201
        buyer_notifications = client.get("/hub/earning/notifications/me", headers=buyer)
        assert buyer_notifications.json()["unread_count"] == 3
        assert any(item["notification_type"] == "marketplace_message" for item in buyer_notifications.json()["items"])
        visible = client.get(f"/hub/orders/{order_id}/messages", headers=buyer)
        assert visible.status_code == 200
        assert visible.json()["items"][0]["message"] == "The first delivery is ready for your review."

        completed = client.post(
            f"/hub/orders/{order_id}/status", headers=buyer,
            json={"status": "completed"}
        )
        assert completed.status_code == 200
        assert completed.json()["status"] == "completed"


def test_order_dispute_is_participant_scoped_and_reviewer_resolved(tmp_path, monkeypatch):
    with TestClient(create_app(tmp_path / "dispute-flow.sqlite3")) as client:
        buyer = {"Authorization": f"Bearer {_login(client, 'dispute-buyer@example.test')}"}
        provider = {"Authorization": f"Bearer {_login(client, 'dispute-provider@example.test')}"}
        order = _create_order(client, buyer, provider)
        outsider = {"Authorization": f"Bearer {_login(client, 'outsider@example.test')}"}

        denied = client.post(
            f"/hub/orders/{order['order_id']}/disputes", headers=outsider,
            json={"reason": "quality", "description": "The delivered work does not match the written requirements."}
        )
        assert denied.status_code == 403

        opened = client.post(
            f"/hub/orders/{order['order_id']}/disputes", headers=buyer,
            json={"reason": "quality", "description": "The delivered work does not match the written requirements."}
        )
        assert opened.status_code == 201
        assert opened.json()["status"] == "open"
        provider_notifications = client.get("/hub/earning/notifications/me", headers=provider)
        assert any(item["notification_type"] == "marketplace_dispute" for item in provider_notifications.json()["items"])
        assert client.get("/hub/review/disputes", headers=provider).status_code == 403

        provider_user = client.app.state.auth_service.authenticate(provider["Authorization"].split(" ", 1)[1])
        monkeypatch.setenv("WORLDCORE_MARKETPLACE_REVIEWER_IDS", str(provider_user["user_id"]))
        self_resolution = client.post(
            f"/hub/disputes/{opened.json()['dispute_id']}/decision", headers=provider,
            json={"decision": "resolved_provider", "note": "Attempted self-review"}
        )
        assert self_resolution.status_code == 403

        reviewer_token = _login(client, "dispute-reviewer@example.test")
        reviewer_user = client.app.state.auth_service.authenticate(reviewer_token)
        monkeypatch.setenv("WORLDCORE_MARKETPLACE_REVIEWER_IDS", str(reviewer_user["user_id"]))
        reviewer = {"Authorization": f"Bearer {reviewer_token}"}
        review_queue = client.get("/hub/review/disputes", headers=reviewer)
        assert review_queue.status_code == 200
        assert len(review_queue.json()["items"]) == 1
        resolved = client.post(
            f"/hub/disputes/{opened.json()['dispute_id']}/decision", headers=reviewer,
            json={"decision": "resolved_buyer", "note": "Reviewed submitted order records"}
        )
        assert resolved.status_code == 200
        assert resolved.json()["status"] == "resolved"
        buyer_after_resolution = client.get("/hub/earning/notifications/me", headers=buyer)
        provider_after_resolution = client.get("/hub/earning/notifications/me", headers=provider)
        assert any(item["notification_type"] == "marketplace_dispute_resolved" for item in buyer_after_resolution.json()["items"])
        assert any(item["notification_type"] == "marketplace_dispute_resolved" for item in provider_after_resolution.json()["items"])
        orders = client.get("/hub/my/orders", headers=buyer).json()["items"]
        assert orders[0]["status"] == "dispute_resolved"
