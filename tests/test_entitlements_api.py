from fastapi.testclient import TestClient

from worldcore.app import create_app


def test_entitlements_endpoint_exposes_permanent_free_core(tmp_path, monkeypatch):
    monkeypatch.delenv("WORLDCORE_PREMIUM_FEATURES", raising=False)
    client = TestClient(create_app(database_path=tmp_path / "entitlements.db"))
    response = client.get("/entitlements")
    assert response.status_code == 200
    payload = response.json()
    assert payload["tier"] == "free"
    assert payload["free_core"]["permanent"] is True
    assert payload["free_core"]["expires"] is False
    assert payload["billing_required_for_free"] is False
    assert "kernel.core" in payload["free_core"]["features"]
    assert payload["premium"]["status"] == "optional_not_granted"
    assert all(item["grant_enabled"] is False for item in payload["premium"]["features"])
    assert all(item["implementation_status"] == "planned" for item in payload["premium"]["features"])


def test_entitlements_endpoint_reads_only_server_configured_grants(tmp_path, monkeypatch):
    monkeypatch.setenv("WORLDCORE_PREMIUM_FEATURES", "analytics.advanced,not.a.real.feature")
    client = TestClient(create_app(database_path=tmp_path / "premium.db"))
    payload = client.get("/entitlements").json()
    states = {item["feature_id"]: item["grant_enabled"] for item in payload["premium"]["features"]}
    assert payload["premium"]["status"] == "partially_granted"
    assert states["analytics.advanced"] is True
    assert states["intelligence.semantic_search"] is False
    assert states["analytics.advanced"] is True
    assert all(item["implementation_status"] == "planned" for item in payload["premium"]["features"])
