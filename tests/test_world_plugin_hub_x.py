from fastapi.testclient import TestClient

from world_plugin_hub_x.api.app import app


def test_health():
    with TestClient(app) as client:
        response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_catalog_lists_core_modules():
    with TestClient(app) as client:
        response = client.get("/v1/catalog/modules")
    assert response.status_code == 200
    ids = {item["id"] for item in response.json()["items"]}
    assert {"world-work", "world-market", "world-learn", "world-cloud", "world-opportunity-radar"} <= ids


def test_create_and_filter_opportunity(tmp_path, monkeypatch):
    from world_plugin_hub_x.api import app as app_module

    monkeypatch.setattr(app_module, "DEFAULT_DB", tmp_path / "test.sqlite3")
    with TestClient(app_module.app) as client:
        payload = {
            "title": "Build a small business website",
            "description": "A customer needs a responsive website with contact form and basic SEO.",
            "category": "development",
            "country_code": "cz",
            "language": "cs",
            "budget_amount": 500,
            "currency": "eur",
        }
        created = client.post("/v1/opportunities", json=payload)
        assert created.status_code == 201
        assert created.json()["country_code"] == "CZ"
        listed = client.get("/v1/opportunities?country_code=CZ&category=development")
        assert listed.status_code == 200
        assert listed.json()["count"] == 1
        assert listed.json()["items"][0]["id"] == created.json()["id"]


def test_invalid_opportunity_is_rejected():
    with TestClient(app) as client:
        response = client.post("/v1/opportunities", json={"title": "bad"})
    assert response.status_code == 422
