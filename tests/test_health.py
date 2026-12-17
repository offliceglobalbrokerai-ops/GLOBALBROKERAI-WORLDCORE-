from fastapi.testclient import TestClient

from worldcore.app import app

client = TestClient(app)


def test_health_endpoint_is_local_and_healthy() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "worldcore"}
