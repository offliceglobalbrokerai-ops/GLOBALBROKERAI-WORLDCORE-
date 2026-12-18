import hashlib
import hmac
import json

from fastapi.testclient import TestClient

from worldcore.app import create_app



def _login(client, email):
    password = "test-password-long-enough"
    registered = client.post("/auth/register", json={
        "email": email, "display_name": "Payment Test User", "password": password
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
    accepted = client.post(
        f"/hub/quotes/{quote.json()['quote_id']}/accept", headers=buyer_headers
    )
    assert accepted.status_code == 201
    return accepted.json()

def _signed_post(client, payload, secret):
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    signature = hmac.new(secret.encode("utf-8"), raw, hashlib.sha256).hexdigest()
    return client.post(
        "/hub/payments/webhooks/sandbox", content=raw,
        headers={"Content-Type": "application/json", "X-Worldcore-Signature": signature}
    )


def test_signed_sandbox_payment_is_idempotent_and_refundable(tmp_path, monkeypatch):
    secret = "local-sandbox-webhook-secret"
    monkeypatch.setenv("WORLDCORE_SANDBOX_WEBHOOK_SECRET", secret)
    monkeypatch.setenv("WORLDCORE_PLATFORM_FEE_BPS", "500")
    with TestClient(create_app(tmp_path / "payment-sandbox.sqlite3")) as client:
        buyer = {"Authorization": f"Bearer {_login(client, 'pay-buyer@example.test')}"}
        provider = {"Authorization": f"Bearer {_login(client, 'pay-provider@example.test')}"}
        order = _create_order(client, buyer, provider)
        capture = {
            "id": "evt_capture_001", "type": "payment.succeeded",
            "data": {"order_id": order["order_id"], "amount_minor": 40000, "currency": "EUR"}
        }
        first = _signed_post(client, capture, secret)
        assert first.status_code == 200
        assert first.json()["payment_status"] == "paid"
        duplicate = _signed_post(client, capture, secret)
        assert duplicate.status_code == 200
        assert duplicate.json()["duplicate"] is True
        altered = {
            "id": "evt_capture_001", "type": "payment.succeeded",
            "data": {"order_id": order["order_id"], "amount_minor": 39900, "currency": "EUR"}
        }
        reused_id = _signed_post(client, altered, secret)
        assert reused_id.status_code == 422

        ledger = client.get("/hub/my/revenue-ledger", headers=provider)
        assert ledger.status_code == 200
        assert len(ledger.json()["items"]) == 1
        assert ledger.json()["items"][0]["gross_minor"] == 40000
        assert ledger.json()["items"][0]["fee_minor"] == 2000
        assert ledger.json()["items"][0]["net_minor"] == 38000
        assert ledger.json()["production_payments_enabled"] is False
        provider_summary = client.get("/hub/my/revenue-summary", headers=provider)
        assert provider_summary.status_code == 200
        assert provider_summary.json()["items"][0]["provider_net_minor"] == 38000
        assert provider_summary.json()["items"][0]["platform_fee_minor"] == 2000
        assert provider_summary.json()["items"][0]["buyer_spend_minor"] == 0
        buyer_summary = client.get("/hub/my/revenue-summary", headers=buyer)
        assert buyer_summary.json()["items"][0]["buyer_spend_minor"] == 40000
        assert buyer_summary.json()["items"][0]["provider_net_minor"] == 0

        refund = {
            "id": "evt_refund_001", "type": "payment.refunded",
            "data": {"order_id": order["order_id"], "amount_minor": 40000, "currency": "EUR"}
        }
        refunded = _signed_post(client, refund, secret)
        assert refunded.status_code == 200
        assert refunded.json()["payment_status"] == "refunded"
        assert len(client.get("/hub/my/revenue-ledger", headers=provider).json()["items"]) == 2
        refunded_summary = client.get("/hub/my/revenue-summary", headers=provider).json()
        assert refunded_summary["items"][0]["provider_net_minor"] == 0
        assert refunded_summary["items"][0]["provider_capture_count"] == 1
        assert refunded_summary["items"][0]["provider_refund_count"] == 1


def test_sandbox_webhook_rejects_invalid_signature(tmp_path, monkeypatch):
    monkeypatch.setenv("WORLDCORE_SANDBOX_WEBHOOK_SECRET", "valid-secret")
    with TestClient(create_app(tmp_path / "payment-invalid.sqlite3")) as client:
        response = client.post(
            "/hub/payments/webhooks/sandbox",
            content=b'{"id":"evt","type":"payment.succeeded","data":{}}',
            headers={"Content-Type": "application/json", "X-Worldcore-Signature": "invalid"}
        )
        assert response.status_code == 401

def test_sandbox_webhook_requires_integer_minor_units(tmp_path, monkeypatch):
    secret = "local-sandbox-webhook-secret"
    monkeypatch.setenv("WORLDCORE_SANDBOX_WEBHOOK_SECRET", secret)
    with TestClient(create_app(tmp_path / "payment-fractional.sqlite3")) as client:
        response = _signed_post(client, {
            "id": "evt_fractional", "type": "payment.succeeded",
            "data": {"order_id": "missing-order", "amount_minor": 1250.5, "currency": "EUR"}
        }, secret)
        assert response.status_code == 422

def test_sandbox_ledger_respects_zero_decimal_currency(tmp_path, monkeypatch):
    secret = "local-sandbox-webhook-secret"
    monkeypatch.setenv("WORLDCORE_SANDBOX_WEBHOOK_SECRET", secret)
    monkeypatch.setenv("WORLDCORE_PLATFORM_FEE_BPS", "500")
    with TestClient(create_app(tmp_path / "payment-jpy.sqlite3")) as client:
        buyer = {"Authorization": f"Bearer {_login(client, 'jpy-buyer@example.test')}"}
        provider = {"Authorization": f"Bearer {_login(client, 'jpy-provider@example.test')}"}
        listing = client.post("/hub/listings", headers=provider, json={
            "title": "Japanese market website",
            "description": "A responsive website package for a Japanese small business.",
            "category": "web-development", "price_amount": 400,
            "currency": "JPY", "delivery_days": 10
        })
        demand = client.post("/hub/demands", headers=buyer, json={
            "title": "Japanese business website",
            "description": "A small business needs a responsive website and contact form.",
            "category": "web-development", "budget_amount": 500, "currency": "JPY"
        })
        quote = client.post(
            f"/hub/demands/{demand.json()['demand_id']}/quotes?listing_id={listing.json()['listing_id']}",
            headers=provider,
            json={"amount": 400, "currency": "JPY", "delivery_days": 10,
                  "message": "I can deliver the agreed responsive website package."}
        )
        order = client.post(f"/hub/quotes/{quote.json()['quote_id']}/accept", headers=buyer).json()
        response = _signed_post(client, {
            "id": "evt_jpy_001", "type": "payment.succeeded",
            "data": {"order_id": order["order_id"], "amount_minor": 400, "currency": "JPY"}
        }, secret)
        assert response.status_code == 200
        ledger = client.get("/hub/my/revenue-ledger", headers=provider).json()["items"][0]
        assert ledger["gross_minor"] == 400
        assert ledger["fee_minor"] == 20
        assert ledger["net_minor"] == 380
