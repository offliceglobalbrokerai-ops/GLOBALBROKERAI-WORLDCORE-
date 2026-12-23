import pytest
from fastapi.testclient import TestClient

from worldcore.kernel_product.server import app

client = TestClient(app)


def test_kernel_product_status_api_requires_configured_token(monkeypatch):
    monkeypatch.delenv("WORLDCORE_KERNEL_API_TOKEN", raising=False)
    response = client.get("/api/kernel/status")
    assert response.status_code == 503
    assert response.json()["detail"] == "Local API authentication is not configured."


@pytest.mark.parametrize("configured", ["short", ""])
def test_kernel_product_status_api_rejects_weak_or_missing_configuration(
    monkeypatch, configured
):
    monkeypatch.setenv("WORLDCORE_KERNEL_API_TOKEN", configured)
    response = client.get(
        "/api/kernel/status", headers={"Authorization": "Bearer any-token"}
    )
    assert response.status_code == 503


def test_kernel_product_status_api_requires_bearer_header(monkeypatch):
    monkeypatch.setenv("WORLDCORE_KERNEL_API_TOKEN", "a" * 48)
    response = client.get("/api/kernel/status")
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_kernel_product_status_api_rejects_wrong_token(monkeypatch):
    monkeypatch.setenv("WORLDCORE_KERNEL_API_TOKEN", "a" * 48)
    response = client.get(
        "/api/kernel/status", headers={"Authorization": "Bearer " + "b" * 48}
    )
    assert response.status_code == 401


def test_kernel_product_status_api_accepts_configured_token(monkeypatch):
    token = "local-development-token-" + "x" * 32
    monkeypatch.setenv("WORLDCORE_KERNEL_API_TOKEN", token)
    response = client.get(
        "/api/kernel/status", headers={"Authorization": f"Bearer {token}"}
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["product"] == "GLOBALBROKERAI Kernel Core"
    assert payload["execution_enabled"] is False
    assert payload["sandbox_verified"] is False
    assert payload["components_expected"] == 8


def test_kernel_product_health_endpoint_stays_minimal_and_public(monkeypatch):
    monkeypatch.delenv("WORLDCORE_KERNEL_API_TOKEN", raising=False)
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "product": "GLOBALBROKERAI Kernel Core",
    }
