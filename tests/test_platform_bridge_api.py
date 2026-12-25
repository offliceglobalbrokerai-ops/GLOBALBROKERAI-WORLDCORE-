from fastapi.testclient import TestClient

from worldcore.app import create_app


def test_authenticated_ai_execution_uses_omega_bridge_and_idempotency(tmp_path):
    app = create_app(tmp_path / "bridge-api.sqlite3")
    with TestClient(app) as client:
        registered = client.post(
            "/auth/register",
            json={
                "email": "bridge-user@example.test",
                "display_name": "Bridge User",
                "password": "Test-password-123!",
            },
        )
        assert registered.status_code == 201

        logged_in = client.post(
            "/auth/login",
            json={
                "email": "bridge-user@example.test",
                "password": "Test-password-123!",
            },
        )
        assert logged_in.status_code == 200
        token = logged_in.json()["access_token"]
        headers = {
            "Authorization": f"Bearer {token}",
            "Idempotency-Key": "bridge-api-request-001",
            "X-Correlation-ID": "bridge-api-correlation-001",
        }
        response = client.post(
            "/ai/orchestrator/subfunctions/001.001/execute",
            json={"action": "status", "payload": {}},
            headers=headers,
        )
        assert response.status_code == 200
        assert response.json()["registered_subfunctions"] == 500

        replay = client.post(
            "/ai/orchestrator/subfunctions/001.001/execute",
            json={"action": "status", "payload": {}},
            headers=headers,
        )
        assert replay.status_code == 403
