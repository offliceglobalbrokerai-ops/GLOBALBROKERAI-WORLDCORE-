import hashlib
import hmac
import json

from fastapi.testclient import TestClient

from tests.test_world_workflows import _create_order, _login
from worldcore.app import create_app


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

        ledger = client.get("/hub/my/revenue-ledger", headers=provider)
        assert ledger.status_code == 200
        assert len(ledger.json()["items"]) == 1
        assert ledger.json()["items"][0]["gross_minor"] == 40000
        assert ledger.json()["items"][0]["fee_minor"] == 2000
        assert ledger.json()["items"][0]["net_minor"] == 38000
        assert ledger.json()["production_payments_enabled"] is False

        refund = {
            "id": "evt_refund_001", "type": "payment.refunded",
            "data": {"order_id": order["order_id"], "amount_minor": 40000, "currency": "EUR"}
        }
        refunded = _signed_post(client, refund, secret)
        assert refunded.status_code == 200
        assert refunded.json()["payment_status"] == "refunded"
        assert len(client.get("/hub/my/revenue-ledger", headers=provider).json()["items"]) == 2


def test_sandbox_webhook_rejects_invalid_signature(tmp_path, monkeypatch):
    monkeypatch.setenv("WORLDCORE_SANDBOX_WEBHOOK_SECRET", "valid-secret")
    with TestClient(create_app(tmp_path / "payment-invalid.sqlite3")) as client:
        response = client.post(
            "/hub/payments/webhooks/sandbox",
            content=b'{"id":"evt","type":"payment.succeeded","data":{}}',
            headers={"Content-Type": "application/json", "X-Worldcore-Signature": "invalid"}
        )
        assert response.status_code == 401
