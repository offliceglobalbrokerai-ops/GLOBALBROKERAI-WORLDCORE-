from fastapi.testclient import TestClient

from worldcore.app import create_app


def test_free_core_status_is_public_read_only_and_permanently_free(tmp_path, monkeypatch):
    monkeypatch.setenv("WORLDCORE_API_TOKEN", "a" * 40)
    monkeypatch.setenv("WORLDCORE_READ_TOKEN", "r" * 40)
    app = create_app(database_path=tmp_path / "free-core-api.db")

    with TestClient(app) as client:
        response = client.get("/free-core/status")

    assert response.status_code == 200
    payload = response.json()
    assert payload["offering_id"] == "worldcore.free"
    assert payload["permanently_free"] is True
    assert payload["billing_required"] is False
    assert payload["remote_license_required"] is False
    assert payload["payment_required"] is False
    assert payload["unknown_features_default_deny"] is True
    assert "kernel.core" in payload["features"]


def test_free_core_status_does_not_expose_mutating_endpoint(tmp_path):
    app = create_app(database_path=tmp_path / "free-core-api-readonly.db")

    with TestClient(app) as client:
        response = client.post("/free-core/status")

    assert response.status_code == 405
