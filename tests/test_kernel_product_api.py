import pytest
from fastapi.testclient import TestClient

from worldcore.kernel_product.server import app

client = TestClient(app)
TOKEN = "local-development-token-" + "x" * 32


def _auth(monkeypatch, **settings):
    monkeypatch.setenv("WORLDCORE_KERNEL_API_TOKEN", TOKEN)
    for key, value in settings.items():
        monkeypatch.setenv(f"WORLDCORE_KERNEL_API_{key.upper()}", value)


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


def test_kernel_product_status_api_accepts_configured_viewer(monkeypatch):
    _auth(monkeypatch, actor_id="local-viewer", role="viewer")
    response = client.get(
        "/api/kernel/status", headers={"Authorization": f"Bearer {TOKEN}"}
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["product"] == "GLOBALBROKERAI Kernel Core"
    assert payload["execution_enabled"] is False
    assert payload["sandbox_verified"] is False
    assert payload["components_expected"] == 8
    assert payload["database"]["modules"] is None


def test_kernel_product_status_api_rejects_invalid_role_configuration(monkeypatch):
    _auth(monkeypatch, actor_id="misconfigured", role="root")
    response = client.get(
        "/api/kernel/status", headers={"Authorization": f"Bearer {TOKEN}"}
    )
    assert response.status_code == 503
    assert response.json()["detail"] == "Local API actor configuration is invalid."


def test_kernel_product_status_api_rejects_invalid_actor_configuration(monkeypatch):
    _auth(monkeypatch, actor_id=" ", role="viewer")
    response = client.get(
        "/api/kernel/status", headers={"Authorization": f"Bearer {TOKEN}"}
    )
    assert response.status_code == 503


def test_kernel_product_health_endpoint_stays_minimal_and_public(monkeypatch):
    monkeypatch.delenv("WORLDCORE_KERNEL_API_TOKEN", raising=False)
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "product": "GLOBALBROKERAI Kernel Core",
    }


def test_kernel_status_accepts_individual_identity_session(monkeypatch, tmp_path):
    from cryptography.fernet import Fernet
    from fastapi.testclient import TestClient
    from worldcore.kernel_product.identity import IdentityStore
    from worldcore.kernel_product import server

    store = IdentityStore(tmp_path / 'identity.sqlite3', encryption_key=Fernet.generate_key().decode())
    store.register('status-user@example.com', 'a sufficiently long password')
    token = store.login('status-user@example.com', 'a sufficiently long password')['access_token']
    monkeypatch.setattr(server, '_identity', store)
    monkeypatch.delenv('WORLDCORE_KERNEL_API_TOKEN', raising=False)
    response = TestClient(server.app).get(
        '/api/kernel/status', headers={'Authorization': 'Bearer ' + token}
    )
    assert response.status_code == 200
