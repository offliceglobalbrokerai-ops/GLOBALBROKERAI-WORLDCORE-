from fastapi.testclient import TestClient
from worldcore.kernel_product.server import app


def test_kernel_product_status_api_is_read_only():
    response = TestClient(app).get("/api/kernel/status")
    assert response.status_code == 200
    payload = response.json()
    assert payload["product"] == "GLOBALBROKERAI Kernel Core"
    assert payload["execution_enabled"] is False
    assert payload["sandbox_verified"] is False
    assert payload["components_expected"] == 8


def test_kernel_product_health_endpoint():
    response = TestClient(app).get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
