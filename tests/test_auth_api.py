"""Public account API tests with session-scoped authorization."""
from fastapi.testclient import TestClient
from worldcore.app import create_app

def test_register_login_profile_and_logout_flow(tmp_path,monkeypatch):
    monkeypatch.setenv("WORLDCORE_API_TOKEN","operator-secret-that-is-long-enough-123456")
    client=TestClient(create_app(tmp_path/"auth-api.sqlite3"))
    created=client.post("/auth/register",json={
        "email":"person@example.com","display_name":"Person","password":"a-long-secure-password"
    })
    assert created.status_code==201
    assert "password_hash" not in created.json()
    login=client.post("/auth/login",json={"email":"PERSON@example.com","password":"a-long-secure-password"})
    assert login.status_code==200
    token=login.json()["access_token"]
    headers={"Authorization":f"Bearer {token}"}
    assert client.get("/auth/me",headers=headers).json()["email"]=="person@example.com"
    updated=client.patch("/auth/profile",headers=headers,json={"display_name":"Updated"})
    assert updated.status_code==200 and updated.json()["display_name"]=="Updated"
    assert client.post("/auth/logout",headers=headers).json()=={"logged_out":True}
    assert client.get("/auth/me",headers=headers).status_code==401

def test_auth_api_rejects_bad_credentials_and_missing_session(tmp_path):
    client=TestClient(create_app(tmp_path/"auth-api.sqlite3"))
    client.post("/auth/register",json={
        "email":"person@example.com","display_name":"Person","password":"a-long-secure-password"
    })
    assert client.post("/auth/login",json={"email":"person@example.com","password":"wrong-password"}).status_code==401
    assert client.get("/auth/me").status_code==401

def test_auth_registration_validates_payload(tmp_path):
    client=TestClient(create_app(tmp_path/"auth-api.sqlite3"))
    assert client.post("/auth/register",json={
        "email":"invalid","display_name":"Person","password":"a-long-secure-password"
    }).status_code==422

def test_duplicate_registration_returns_conflict(tmp_path):
    client=TestClient(create_app(tmp_path/"auth-api.sqlite3"))
    payload={"email":"person@example.com","display_name":"Person","password":"a-long-secure-password"}
    assert client.post("/auth/register",json=payload).status_code==201
    assert client.post("/auth/register",json=payload).status_code==409


def test_mfa_enrollment_and_login_requires_second_factor(tmp_path, monkeypatch):
    import base64
    import os
    import time
    from worldcore.auth.mfa import MFAManager

    monkeypatch.setenv(
        "WORLDCORE_MFA_ENCRYPTION_KEY",
        base64.urlsafe_b64encode(os.urandom(32)).decode("ascii"),
    )
    client = TestClient(create_app(tmp_path / "mfa-api.sqlite3"))
    created = client.post("/auth/register", json={
        "email": "mfa@example.com", "display_name": "MFA", "password": "a-long-secure-password"
    })
    assert created.status_code == 201
    login = client.post("/auth/login", json={
        "email": "mfa@example.com", "password": "a-long-secure-password"
    })
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    old_login = client.post("/auth/login", json={
        "email": "mfa@example.com", "password": "a-long-secure-password"
    })
    old_headers = {
        "Authorization": f"Bearer {old_login.json()['access_token']}"
    }
    enrolled = client.post("/auth/mfa/enroll", headers=headers)
    assert enrolled.status_code == 200
    secret = base64.b32decode(enrolled.json()["secret"] + "=" * (-len(enrolled.json()["secret"]) % 8))
    code = MFAManager._totp(secret, int(time.time()) // 30)
    confirmed = client.post("/auth/mfa/confirm", headers=headers, json={"code": code})
    assert confirmed.status_code == 200
    assert len(confirmed.json()["recovery_codes"]) == 10
    assert client.get("/auth/mfa/status", headers=headers).json()["enabled"] is True
    assert client.get("/auth/me", headers=old_headers).status_code == 403

    client.post("/auth/logout", headers=headers)
    second_login = client.post("/auth/login", json={
        "email": "mfa@example.com", "password": "a-long-secure-password"
    })
    assert second_login.status_code == 200
    assert second_login.json()["mfa_required"] is True
    assert "access_token" not in second_login.json()
    challenge = second_login.json()["challenge_token"]
    verify_code = MFAManager._totp(secret, int(time.time()) // 30 + 1)
    verified = client.post("/auth/mfa/verify", json={
        "challenge_token": challenge, "code": verify_code
    })
    assert verified.status_code == 200
    assert verified.json()["access_token"]


def test_mfa_missing_encryption_key_fails_closed(tmp_path, monkeypatch):
    monkeypatch.delenv("WORLDCORE_MFA_ENCRYPTION_KEY", raising=False)
    client = TestClient(create_app(tmp_path / "mfa-no-key.sqlite3"))
    created = client.post("/auth/register", json={
        "email": "no-key@example.com", "display_name": "No Key",
        "password": "a-long-secure-password",
    })
    login = client.post("/auth/login", json={
        "email": "no-key@example.com", "password": "a-long-secure-password",
    })
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    response = client.post("/auth/mfa/enroll", headers=headers)
    assert response.status_code == 503


def test_organization_owner_must_complete_mfa_before_using_account_api(
    tmp_path, monkeypatch
):
    import base64
    import os
    import time
    from worldcore.auth.mfa import MFAManager

    monkeypatch.setenv(
        "WORLDCORE_MFA_ENCRYPTION_KEY",
        base64.urlsafe_b64encode(os.urandom(32)).decode("ascii"),
    )
    client = TestClient(create_app(tmp_path / "owner-mfa.sqlite3"))
    client.post("/auth/register", json={
        "email": "owner@example.com", "display_name": "Owner",
        "password": "a-long-secure-password",
    })
    login = client.post("/auth/login", json={
        "email": "owner@example.com", "password": "a-long-secure-password",
    })
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    organization = client.post("/organizations", headers=headers, json={"name": "Owner Org"})
    assert organization.status_code == 201
    assert client.get("/auth/me", headers=headers).status_code == 403
    assert client.get("/auth/mfa/status", headers=headers).json()["required"] is True

    enrollment = client.post("/auth/mfa/enroll", headers=headers)
    assert enrollment.status_code == 200
    secret = base64.b32decode(
        enrollment.json()["secret"] + "=" * (-len(enrollment.json()["secret"]) % 8)
    )
    code = MFAManager._totp(secret, int(time.time()) // 30)
    confirmed = client.post("/auth/mfa/confirm", headers=headers, json={"code": code})
    assert confirmed.status_code == 200
    assert client.get("/auth/me", headers=headers).status_code == 200


def test_account_locale_and_market_preferences_api(tmp_path):
    client = TestClient(create_app(tmp_path / "account-preferences-api.sqlite3"))
    client.post("/auth/register", json={
        "email": "locale@example.com", "display_name": "Locale",
        "password": "a-long-secure-password",
    })
    login = client.post("/auth/login", json={
        "email": "locale@example.com", "password": "a-long-secure-password",
    })
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    default = client.get("/auth/preferences", headers=headers)
    assert default.status_code == 200
    assert default.json()["language"] == "en"
    assert default.json()["country_code"] is None

    updated = client.patch("/auth/preferences", headers=headers, json={
        "language": "cs-CZ",
        "country_code": "CZ",
        "currency_code": "CZK",
        "time_zone": "Europe/Prague",
        "customer_type": "entrepreneur",
    })
    assert updated.status_code == 200
    assert updated.json()["country_name"] == "Czechia"
    assert updated.json()["market"]["status"] == "unverified"
    assert updated.json()["market"]["payment_status"] == "unknown"

    options = client.get("/auth/preferences/options", headers=headers)
    assert options.status_code == 200
    assert len(options.json()["countries"]) == 249
    assert client.patch(
        "/auth/preferences", headers=headers, json={"time_zone": "Not/A_Zone"}
    ).status_code == 422


def test_account_registration_can_save_localized_entry_preferences(tmp_path):
    client = TestClient(create_app(tmp_path / "localized-registration.sqlite3"))
    created = client.post("/auth/register", json={
        "email": "localized@example.com",
        "display_name": "Localized",
        "password": "a-long-secure-password",
        "language": "cs-CZ",
        "country_code": "CZ",
        "currency_code": "CZK",
        "time_zone": "Europe/Prague",
        "customer_type": "entrepreneur",
    })
    assert created.status_code == 201
    login = client.post("/auth/login", json={
        "email": "localized@example.com", "password": "a-long-secure-password",
    })
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    preferences = client.get("/auth/preferences", headers=headers).json()
    assert preferences["language"] == "cs-CZ"
    assert preferences["country_code"] == "CZ"
    assert preferences["customer_type"] == "entrepreneur"


def test_invalid_registration_preferences_do_not_create_account(tmp_path):
    client = TestClient(create_app(tmp_path / "invalid-localized-registration.sqlite3"))
    response = client.post("/auth/register", json={
        "email": "invalid-locale@example.com",
        "display_name": "Invalid Locale",
        "password": "a-long-secure-password",
        "country_code": "ZZ",
    })
    assert response.status_code == 422
    login = client.post("/auth/login", json={
        "email": "invalid-locale@example.com",
        "password": "a-long-secure-password",
    })
    assert login.status_code == 401


def test_session_inventory_api_and_cross_account_revocation_is_denied(tmp_path):
    client = TestClient(create_app(tmp_path / "session-inventory-api.sqlite3"))
    first = client.post("/auth/register", json={
        "email": "first@example.com", "display_name": "First",
        "password": "a-long-secure-password",
    })
    second = client.post("/auth/register", json={
        "email": "second@example.com", "display_name": "Second",
        "password": "another-long-secure-password",
    })
    first_token = client.post("/auth/login", json={
        "email": "first@example.com", "password": "a-long-secure-password",
    }).json()["access_token"]
    second_token = client.post("/auth/login", json={
        "email": "second@example.com", "password": "another-long-secure-password",
    }).json()["access_token"]
    first_headers = {"Authorization": f"Bearer {first_token}"}
    second_headers = {"Authorization": f"Bearer {second_token}"}

    inventory = client.get("/auth/sessions", headers=first_headers)
    assert inventory.status_code == 200
    assert len(inventory.json()["sessions"]) == 1
    assert inventory.json()["current_session_id"]
    assert "token_hash" not in inventory.json()["sessions"][0]
    assert "access_token" not in inventory.json()["sessions"][0]

    foreign_session = client.get("/auth/sessions", headers=second_headers).json()
    foreign_id = foreign_session["current_session_id"]
    denied = client.delete(
        f"/auth/sessions/{foreign_id}", headers=first_headers
    )
    assert denied.status_code == 404
    assert client.get("/auth/me", headers=second_headers).status_code == 200

    own_id = inventory.json()["current_session_id"]
    revoked = client.delete(f"/auth/sessions/{own_id}", headers=first_headers)
    assert revoked.status_code == 200
    assert client.get("/auth/me", headers=first_headers).status_code == 401


def test_revoke_all_sessions_api_invalidates_current_and_other_sessions(tmp_path):
    client = TestClient(create_app(tmp_path / "session-revoke-all-api.sqlite3"))
    client.post("/auth/register", json={
        "email": "all@example.com", "display_name": "All",
        "password": "a-long-secure-password",
    })
    one = client.post("/auth/login", json={
        "email": "all@example.com", "password": "a-long-secure-password",
    }).json()["access_token"]
    two = client.post("/auth/login", json={
        "email": "all@example.com", "password": "a-long-secure-password",
    }).json()["access_token"]
    result = client.post(
        "/auth/sessions/revoke-all",
        headers={"Authorization": f"Bearer {one}"},
    )
    assert result.status_code == 200
    assert result.json()["revoked_count"] == 2
    assert client.get(
        "/auth/me", headers={"Authorization": f"Bearer {one}"}
    ).status_code == 401
    assert client.get(
        "/auth/me", headers={"Authorization": f"Bearer {two}"}
    ).status_code == 401

def test_kernel_self_doctor_requires_account_and_operator_role(tmp_path, monkeypatch):
    monkeypatch.setenv("WORLDCORE_API_TOKEN", "operator-secret-that-is-long-enough-123456")
    client = TestClient(create_app(tmp_path / "kernel-self-doctor-auth.sqlite3"))
    created = client.post("/auth/register", json={
        "email": "kernel-reader@example.com",
        "display_name": "Kernel Reader",
        "password": "a-long-secure-password",
    })
    assert created.status_code == 201
    login = client.post("/auth/login", json={
        "email": "kernel-reader@example.com",
        "password": "a-long-secure-password",
    })
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    assert client.get("/kernel/self-doctor").status_code == 401
    assert client.get("/kernel/self-doctor", headers=headers).status_code == 403




def test_kernel_recovery_assessment_requires_account_and_operator_role(tmp_path, monkeypatch):
    monkeypatch.setenv("WORLDCORE_API_TOKEN", "operator-secret-that-is-long-enough-123456")
    client = TestClient(create_app(tmp_path / "kernel-recovery-auth.sqlite3"))
    created = client.post("/auth/register", json={
        "email": "recovery-reader@example.com",
        "display_name": "Recovery Reader",
        "password": "a-long-secure-password",
    })
    assert created.status_code == 201
    login = client.post("/auth/login", json={
        "email": "recovery-reader@example.com",
        "password": "a-long-secure-password",
    })
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    assert client.get("/kernel/recovery-assessment").status_code == 401
    assert client.get("/kernel/recovery-assessment", headers=headers).status_code == 403
