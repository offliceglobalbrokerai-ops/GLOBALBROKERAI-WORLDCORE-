from fastapi.testclient import TestClient

from worldcore.app import create_app


def _account(client: TestClient, email: str) -> str:
    registered = client.post(
        "/auth/register",
        json={"email": email, "display_name": email.split("@")[0], "password": "a-very-long-test-password"},
    )
    assert registered.status_code == 201
    logged_in = client.post(
        "/auth/login",
        json={"email": email, "password": "a-very-long-test-password"},
    )
    assert logged_in.status_code == 200
    return logged_in.json()["access_token"]


def test_authenticated_buyer_and_provider_can_match(tmp_path):
    app = create_app(tmp_path / "hub-test.sqlite3")
    with TestClient(app) as client:
        seller_token = _account(client, "seller@example.test")
        buyer_token = _account(client, "buyer@example.test")

        unauthenticated = client.get("/hub/listings")
        assert unauthenticated.status_code == 401

        listing_response = client.post(
            "/hub/listings",
            headers={"Authorization": f"Bearer {seller_token}"},
            json={
                "title": "Small business website setup",
                "description": "I build a responsive website with contact form and basic search setup.",
                "category": "web-development",
                "price_amount": 350,
                "currency": "eur",
                "delivery_days": 7,
            },
        )
        assert listing_response.status_code == 201
        listing = listing_response.json()
        assert listing["currency"] == "EUR"

        demand_response = client.post(
            "/hub/demands",
            headers={"Authorization": f"Bearer {buyer_token}"},
            json={
                "title": "Need a website for my local business",
                "description": "I need a responsive website with a contact form and clear service pages.",
                "category": "web-development",
                "budget_amount": 500,
                "currency": "EUR",
            },
        )
        assert demand_response.status_code == 201
        demand = demand_response.json()

        matches = client.get(
            f"/hub/demands/{demand['demand_id']}/matches",
            headers={"Authorization": f"Bearer {buyer_token}"},
        )
        assert matches.status_code == 200
        assert [item["listing_id"] for item in matches.json()["items"]] == [listing["listing_id"]]

        interest = client.post(
            f"/hub/demands/{demand['demand_id']}/interests",
            params={"listing_id": listing["listing_id"]},
            headers={"Authorization": f"Bearer {seller_token}"},
        )
        assert interest.status_code == 201
        assert interest.json()["status"] == "pending"

        buyer_interests = client.get(
            "/hub/my/interests",
            headers={"Authorization": f"Bearer {buyer_token}"},
        )
        assert buyer_interests.status_code == 200
        assert buyer_interests.json()["items"][0]["interest_id"] == interest.json()["interest_id"]


def test_provider_cannot_respond_to_own_demand(tmp_path):
    app = create_app(tmp_path / "hub-owner-test.sqlite3")
    with TestClient(app) as client:
        token = _account(client, "same@example.test")
        headers = {"Authorization": f"Bearer {token}"}
        listing = client.post(
            "/hub/listings",
            headers=headers,
            json={
                "title": "Translation service Czech English",
                "description": "Professional translation of short business documents between Czech and English.",
                "category": "translation",
                "currency": "EUR",
            },
        )
        demand = client.post(
            "/hub/demands",
            headers=headers,
            json={
                "title": "Need a Czech English translation",
                "description": "I need a short business document translated from Czech into English.",
                "category": "translation",
                "currency": "EUR",
            },
        )
        response = client.post(
            f"/hub/demands/{demand.json()['demand_id']}/interests",
            params={"listing_id": listing.json()["listing_id"]},
            headers=headers,
        )
        assert response.status_code == 409
