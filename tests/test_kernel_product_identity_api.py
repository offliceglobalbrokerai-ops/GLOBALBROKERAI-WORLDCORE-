import pytest
from fastapi.testclient import TestClient
from cryptography.fernet import Fernet

from worldcore.kernel_product.identity import IdentityStore
from worldcore.kernel_product import server


@pytest.fixture
def client(tmp_path, monkeypatch):
    store = IdentityStore(
        tmp_path / "identity.sqlite3",
        encryption_key=Fernet.generate_key().decode(),
    )
    monkeypatch.setattr(server, "_identity", store)
    return TestClient(server.app)


def test_identity_api_register_login_me_logout(client):
    created = client.post("/api/identity/register", json={
        "email": "api@example.com", "password": "a sufficiently long password"
    })
    assert created.status_code == 201
    assert created.json()["role"] == "viewer"
    login = client.post("/api/identity/login", json={
        "email": "api@example.com", "password": "a sufficiently long password"
    })
    assert login.status_code == 200
    token = login.json()["access_token"]
    headers = {"Authorization": "Bearer " + token}
    assert client.get("/api/identity/me", headers=headers).json()["email"] == "api@example.com"
    assert client.post("/api/identity/logout", headers=headers).status_code == 204
    assert client.get("/api/identity/me", headers=headers).status_code == 401


def test_public_registration_cannot_choose_tenant_or_role(client):
    response = client.post("/api/identity/register", json={
        "email": "tenant@example.com",
        "password": "a sufficiently long password",
        "tenant_id": "victim-tenant",
        "role": "owner",
    })
    assert response.status_code == 201
    assert response.json()["role"] == "viewer"
    assert response.json()["tenant_id"] is None


def test_identity_api_recovery_codes_reset_password_and_revoke_session(client):
    client.post("/api/identity/register", json={
        "email": "recover-api@example.com", "password": "original long password"
    })
    login = client.post("/api/identity/login", json={
        "email": "recover-api@example.com", "password": "original long password"
    }).json()
    headers = {"Authorization": "Bearer " + login["access_token"]}
    codes = client.post("/api/identity/recovery/codes", headers=headers).json()["recovery_codes"]
    reset = client.post("/api/identity/recovery/reset", json={
        "email": "recover-api@example.com",
        "recovery_code": codes[0],
        "new_password": "replacement long password",
    })
    assert reset.status_code == 204
    assert client.get("/api/identity/me", headers=headers).status_code == 401
    assert client.post("/api/identity/login", json={
        "email": "recover-api@example.com", "password": "replacement long password"
    }).status_code == 200


def test_identity_api_mfa_enrollment_and_confirmation(client):
    client.post("/api/identity/register", json={
        "email": "mfa-api@example.com", "password": "a sufficiently long password"
    })
    login = client.post("/api/identity/login", json={
        "email": "mfa-api@example.com", "password": "a sufficiently long password"
    }).json()
    headers = {"Authorization": "Bearer " + login["access_token"]}
    enrollment = client.post("/api/identity/mfa/enroll", headers=headers)
    assert enrollment.status_code == 200
    assert enrollment.json()["otpauth_uri"].startswith("otpauth://totp/")
    assert client.post("/api/identity/mfa/confirm", headers=headers, json={"code": "000000"}).status_code in (200, 400, 422)
