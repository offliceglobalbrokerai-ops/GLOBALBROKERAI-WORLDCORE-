from fastapi.testclient import TestClient

from worldcore.app import create_app


def _account(client: TestClient, email: str) -> str:
    payload = {
        "email": email,
        "display_name": email.split("@")[0],
        "password": "a-very-long-test-password",
    }
    registered = client.post("/auth/register", json=payload)
    assert registered.status_code == 201
    logged_in = client.post(
        "/auth/login",
        json={"email": email, "password": payload["password"]},
    )
    assert logged_in.status_code == 200
    return logged_in.json()["access_token"]


def _listing(client: TestClient, token: str) -> dict:
    response = client.post(
        "/hub/listings",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "title": "Small business website setup",
            "description": (
                "I build a responsive website with contact form "
                "and basic search setup."
            ),
            "category": "web-development",
            "price_amount": 350,
            "currency": "EUR",
            "delivery_days": 7,
        },
    )
    assert response.status_code == 201
    return response.json()


def _demand(client: TestClient, token: str) -> dict:
    response = client.post(
        "/hub/demands",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "title": "Need a website for my local business",
            "description": (
                "I need a responsive website with a contact form "
                "and clear service pages."
            ),
            "category": "web-development",
            "budget_amount": 500,
            "currency": "EUR",
        },
    )
    assert response.status_code == 201
    return response.json()


def _quote(client: TestClient, seller_token: str, demand_id: str, listing_id: str):
    return client.post(
        f"/hub/demands/{demand_id}/quotes",
        params={"listing_id": listing_id},
        headers={"Authorization": f"Bearer {seller_token}"},
        json={
            "amount": 420,
            "currency": "EUR",
            "delivery_days": 8,
            "message": (
                "I can deliver the agreed responsive website and "
                "contact form within eight working days."
            ),
        },
    )


def test_authenticated_buyer_and_provider_can_match_and_exchange_interest(tmp_path):
    app = create_app(tmp_path / "hub-test.sqlite3")
    with TestClient(app) as client:
        seller_token = _account(client, "seller@example.test")
        buyer_token = _account(client, "buyer@example.test")

        unauthenticated = client.get("/hub/listings")
        assert unauthenticated.status_code == 401

        listing = _listing(client, seller_token)
        assert listing["currency"] == "EUR"
        demand = _demand(client, buyer_token)

        matches = client.get(
            f"/hub/demands/{demand['demand_id']}/matches",
            headers={"Authorization": f"Bearer {buyer_token}"},
        )
        assert matches.status_code == 200
        assert [item["listing_id"] for item in matches.json()["items"]] == [
            listing["listing_id"]
        ]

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
        assert buyer_interests.json()["items"][0]["interest_id"] == (
            interest.json()["interest_id"]
        )


def test_provider_cannot_respond_to_own_demand(tmp_path):
    app = create_app(tmp_path / "hub-owner-test.sqlite3")
    with TestClient(app) as client:
        token = _account(client, "same@example.test")
        listing = _listing(client, token)
        demand = _demand(client, token)
        response = client.post(
            f"/hub/demands/{demand['demand_id']}/interests",
            params={"listing_id": listing["listing_id"]},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 409


def test_buyer_can_accept_one_provider_quote_and_create_order(tmp_path):
    app = create_app(tmp_path / "hub-quote-test.sqlite3")
    with TestClient(app) as client:
        seller_token = _account(client, "seller-quote@example.test")
        buyer_token = _account(client, "buyer-quote@example.test")
        listing = _listing(client, seller_token)
        demand = _demand(client, buyer_token)

        quote = _quote(
            client, seller_token, demand["demand_id"], listing["listing_id"]
        )
        assert quote.status_code == 201
        quote_data = quote.json()
        assert quote_data["status"] == "pending"

        forbidden = client.post(
            f"/hub/quotes/{quote_data['quote_id']}/accept",
            headers={"Authorization": f"Bearer {seller_token}"},
        )
        assert forbidden.status_code == 403

        accepted = client.post(
            f"/hub/quotes/{quote_data['quote_id']}/accept",
            headers={"Authorization": f"Bearer {buyer_token}"},
        )
        assert accepted.status_code == 201
        order = accepted.json()
        assert order["status"] == "accepted"
        assert order["payment_status"] == "not_integrated"
        assert order["agreed_amount"] == 420

        seller_orders = client.get(
            "/hub/my/orders",
            headers={"Authorization": f"Bearer {seller_token}"},
        )
        buyer_orders = client.get(
            "/hub/my/orders",
            headers={"Authorization": f"Bearer {buyer_token}"},
        )
        assert seller_orders.status_code == buyer_orders.status_code == 200
        assert seller_orders.json()["items"][0]["order_id"] == order["order_id"]
        assert buyer_orders.json()["items"][0]["order_id"] == order["order_id"]

        duplicate_acceptance = client.post(
            f"/hub/quotes/{quote_data['quote_id']}/accept",
            headers={"Authorization": f"Bearer {buyer_token}"},
        )
        assert duplicate_acceptance.status_code == 409


def test_quote_must_be_owned_by_provider_and_use_demand_currency(tmp_path):
    app = create_app(tmp_path / "hub-quote-guards.sqlite3")
    with TestClient(app) as client:
        seller_token = _account(client, "seller-guard@example.test")
        other_token = _account(client, "other-guard@example.test")
        buyer_token = _account(client, "buyer-guard@example.test")
        listing = _listing(client, seller_token)
        demand = _demand(client, buyer_token)

        not_owner = _quote(
            client, other_token, demand["demand_id"], listing["listing_id"]
        )
        assert not_owner.status_code == 403

        wrong_currency = client.post(
            f"/hub/demands/{demand['demand_id']}/quotes",
            params={"listing_id": listing["listing_id"]},
            headers={"Authorization": f"Bearer {seller_token}"},
            json={
                "amount": 400,
                "currency": "USD",
                "delivery_days": 5,
                "message": (
                    "I can provide the requested website and "
                    "deliver it within five working days."
                ),
            },
        )
        assert wrong_currency.status_code == 409


def test_accepting_quote_rejects_competing_quotes_for_same_demand(tmp_path):
    app = create_app(tmp_path / "hub-competing-quotes.sqlite3")
    with TestClient(app) as client:
        seller_one = _account(client, "seller-one@example.test")
        seller_two = _account(client, "seller-two@example.test")
        buyer = _account(client, "buyer-competing@example.test")
        listing_one = _listing(client, seller_one)
        listing_two = _listing(client, seller_two)
        demand = _demand(client, buyer)

        quote_one = _quote(
            client, seller_one, demand["demand_id"], listing_one["listing_id"]
        )
        quote_two = _quote(
            client, seller_two, demand["demand_id"], listing_two["listing_id"]
        )
        assert quote_one.status_code == quote_two.status_code == 201

        accepted = client.post(
            f"/hub/quotes/{quote_one.json()['quote_id']}/accept",
            headers={"Authorization": f"Bearer {buyer}"},
        )
        assert accepted.status_code == 201

        seller_two_quotes = client.get(
            "/hub/my/quotes",
            headers={"Authorization": f"Bearer {seller_two}"},
        )
        assert seller_two_quotes.status_code == 200
        assert seller_two_quotes.json()["items"][0]["status"] == "rejected"

        second_acceptance = client.post(
            f"/hub/quotes/{quote_two.json()['quote_id']}/accept",
            headers={"Authorization": f"Bearer {buyer}"},
        )
        assert second_acceptance.status_code == 409


def test_quote_cannot_exceed_buyer_budget(tmp_path):
    app = create_app(tmp_path / "hub-budget-guard.sqlite3")
    with TestClient(app) as client:
        seller_token = _account(client, "seller-budget@example.test")
        buyer_token = _account(client, "buyer-budget@example.test")
        listing = _listing(client, seller_token)
        demand = _demand(client, buyer_token)

        over_budget = client.post(
            f"/hub/demands/{demand['demand_id']}/quotes",
            params={"listing_id": listing["listing_id"]},
            headers={"Authorization": f"Bearer {seller_token}"},
            json={
                "amount": 501,
                "currency": "EUR",
                "delivery_days": 5,
                "message": (
                    "I can deliver the requested business website "
                    "within five working days."
                ),
            },
        )
        assert over_budget.status_code == 409
