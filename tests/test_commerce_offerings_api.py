"""Public commerce catalogue API tests."""
from fastapi.testclient import TestClient

from worldcore.app import create_app


def test_public_offerings_catalogue_is_read_only_and_marks_only_free_core_sellable(tmp_path):
    client = TestClient(create_app(tmp_path / "offerings.sqlite3"))

    response = client.get("/commerce/offerings")

    assert response.status_code == 200
    payload = response.json()
    offerings = payload["offerings"]
    assert len(offerings) >= 1
    free = next(item for item in offerings if item["offering_id"] == "worldcore.free")
    assert free["availability"] == "available"
    assert free["billing_model"] == "free"
    assert free["permanently_free"] is True
    assert payload["sellable_offering_ids"] == ["worldcore.free"]
    assert payload["checkout_enabled"] is False


def test_public_offerings_catalogue_requires_no_customer_session(tmp_path):
    client = TestClient(create_app(tmp_path / "offerings.sqlite3"))

    response = client.get("/commerce/offerings")

    assert response.status_code == 200
    assert all(
        item["availability"] in {"available", "planned", "beta", "retired"}
        for item in response.json()["offerings"]
    )
