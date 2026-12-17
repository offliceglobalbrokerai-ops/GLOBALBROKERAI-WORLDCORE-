from fastapi.testclient import TestClient

from worldcore.app import create_app

def test_entitlements_endpoint_exposes_permanent_free_core(tmp_path):
    client = TestClient(create_app(database_path=tmp_path / "entitlements.db"))
    response = client.get("/entitlements")
    assert response.status_code == 200
    payload = response.json()
    assert payload["tier"] == "free"
    assert payload["free_core"]["permanent"] is True
    assert payload["free_core"]["expires"] is False
    assert payload["billing_required_for_free"] is False
    assert "kernel.core" in payload["free_core"]["features"]
    assert payload["premium"]["status"] == "optional_not_activated"
