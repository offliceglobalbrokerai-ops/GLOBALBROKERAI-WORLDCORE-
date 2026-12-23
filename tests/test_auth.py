"""Authentication service regression tests; no external mail or identity provider."""
import pytest
from worldcore.auth import AuthService
from worldcore.auth.passwords import hash_password,verify_password

def test_password_hash_is_salted_and_verifiable():
    one=hash_password("correct horse battery staple")
    two=hash_password("correct horse battery staple")
    assert one!=two and verify_password("correct horse battery staple",one)
    assert not verify_password("wrong password",one)

def test_registration_login_and_persistent_session(tmp_path):
    path=str(tmp_path/"auth.sqlite3")
    auth=AuthService(path)
    user=auth.register(email="Person@Example.com",display_name="Person",password="a-long-secure-password")
    logged=auth.login(email="person@example.com",password="a-long-secure-password")
    assert logged is not None
    public,token=logged
    assert public["user_id"]==user["user_id"] and "password_hash" not in public
    assert AuthService(path).authenticate(token)["user_id"]==user["user_id"]

def test_duplicate_email_is_case_insensitive(tmp_path):
    auth=AuthService(str(tmp_path/"auth.sqlite3"))
    auth.register(email="user@example.com",display_name="User",password="a-long-secure-password")
    with pytest.raises(ValueError,match="already exists"):
        auth.register(email="USER@example.com",display_name="Other",password="another-long-password")

def test_bad_password_and_unknown_email_do_not_login(tmp_path):
    auth=AuthService(str(tmp_path/"auth.sqlite3"))
    auth.register(email="user@example.com",display_name="User",password="a-long-secure-password")
    assert auth.login(email="user@example.com",password="wrong-password") is None
    assert auth.login(email="missing@example.com",password="wrong-password") is None

def test_session_expiry_and_logout(tmp_path):
    from worldcore.auth.sessions import SessionManager
    from worldcore.auth.store import AuthStore
    path=tmp_path/"auth.sqlite3"
    auth=AuthService(str(path))
    user=auth.register(email="user@example.com",display_name="User",password="a-long-secure-password")
    sessions=SessionManager(AuthStore(path),lifetime_seconds=300)
    token=sessions.create(user["user_id"],now=1000)
    assert sessions.resolve(token,now=1299) is not None
    assert sessions.resolve(token,now=1300) is None
    token2=sessions.create(user["user_id"],now=1000)
    assert sessions.revoke(token2) and sessions.resolve(token2,now=1001) is None

def test_email_verification_is_single_use(tmp_path):
    auth=AuthService(str(tmp_path/"auth.sqlite3"))
    user=auth.register(email="user@example.com",display_name="User",password="a-long-secure-password")
    token=auth.issue_email_verification(user["user_id"])
    assert auth.verify_email(token) and not auth.verify_email(token)
    assert auth.users.get(user["user_id"])["email_verified"]==1

def test_password_reset_revokes_sessions_and_is_single_use(tmp_path):
    auth=AuthService(str(tmp_path/"auth.sqlite3"))
    auth.register(email="user@example.com",display_name="User",password="old-long-password")
    _,session=auth.login(email="user@example.com",password="old-long-password")
    reset=auth.issue_password_reset("USER@example.com")
    assert reset and auth.reset_password(reset,"new-long-password")
    assert auth.authenticate(session) is None
    assert not auth.reset_password(reset,"other-new-password")
    assert auth.login(email="user@example.com",password="new-long-password") is not None

def test_session_inventory_and_user_scoped_revocation(tmp_path):
    auth = AuthService(str(tmp_path / "session-inventory.sqlite3"))
    first = auth.register(
        email="first@example.com", display_name="First",
        password="a-long-secure-password",
    )
    second = auth.register(
        email="second@example.com", display_name="Second",
        password="another-long-secure-password",
    )
    first_login = auth.login(
        email="first@example.com", password="a-long-secure-password"
    )
    second_login = auth.login(
        email="second@example.com", password="another-long-secure-password"
    )
    assert first_login and second_login
    first_token = first_login[1]
    sessions = auth.list_sessions(first["user_id"])
    assert len(sessions) == 1
    session_id = sessions[0]["session_id"]
    assert "token_hash" not in sessions[0]
    assert "access_token" not in sessions[0]

    # A user cannot revoke another account's session by guessing its ID.
    other_session_id = auth.list_sessions(second["user_id"])[0]["session_id"]
    assert auth.revoke_session(first["user_id"], other_session_id) is False
    assert auth.authenticate(second_login[1]) is not None

    assert auth.revoke_session(first["user_id"], session_id) is True
    assert auth.revoke_session(first["user_id"], session_id) is False
    assert auth.authenticate(first_token) is None
    assert auth.authenticate(second_login[1]) is not None


def test_revoke_all_sessions_invalidates_every_user_session(tmp_path):
    auth = AuthService(str(tmp_path / "revoke-all.sqlite3"))
    user = auth.register(
        email="all@example.com", display_name="All",
        password="a-long-secure-password",
    )
    one = auth.login(email="all@example.com", password="a-long-secure-password")
    two = auth.login(email="all@example.com", password="a-long-secure-password")
    assert one and two
    assert auth.revoke_all_sessions(user["user_id"]) == 2
    assert auth.authenticate(one[1]) is None
    assert auth.authenticate(two[1]) is None
    assert all(row["revoked_at"] for row in auth.list_sessions(user["user_id"]))


def test_validation_rejects_short_password_bad_email_and_empty_name(tmp_path):
    auth=AuthService(str(tmp_path/"auth.sqlite3"))
    with pytest.raises(ValueError): auth.register(email="user@example.com",display_name="User",password="short")
    with pytest.raises(ValueError): auth.register(email="invalid",display_name="User",password="a-long-secure-password")
    with pytest.raises(ValueError): auth.register(email="user@example.com",display_name=" ",password="a-long-secure-password")

def test_invalid_reset_password_does_not_consume_valid_token(tmp_path):
    auth=AuthService(str(tmp_path/"auth.sqlite3"))
    auth.register(email="reset@example.com",display_name="Reset",password="old-long-password")
    token=auth.issue_password_reset("reset@example.com")
    with pytest.raises(ValueError):
        auth.reset_password(token,"too-short")
    assert auth.reset_password(token,"new-valid-password")


def test_password_login_cannot_bypass_enabled_mfa(tmp_path, monkeypatch):
    import base64
    import os
    import time
    from worldcore.auth.mfa import MFAManager

    monkeypatch.setenv(
        "WORLDCORE_MFA_ENCRYPTION_KEY",
        base64.urlsafe_b64encode(os.urandom(32)).decode("ascii"),
    )
    auth = AuthService(str(tmp_path / "mfa-service.sqlite3"))
    user = auth.register(
        email="mfa@example.com", display_name="MFA", password="a-long-secure-password"
    )
    enrollment = auth.mfa.begin_enrollment(user["user_id"], user["email"])
    secret = base64.b32decode(
        enrollment["secret"] + "=" * (-len(enrollment["secret"]) % 8)
    )
    code = MFAManager._totp(secret, int(time.time()) // 30)
    auth.mfa.confirm_enrollment(user["user_id"], code)
    assert auth.login(email="mfa@example.com", password="a-long-secure-password") is None
    started = auth.login_start(email="mfa@example.com", password="a-long-secure-password")
    assert started and started["mfa_required"]
    valid = MFAManager._totp(secret, int(time.time()) // 30 + 1)
    completed = auth.complete_mfa_login(started["challenge_token"], valid)
    assert completed is not None
    assert auth.authenticate(completed[1])["mfa_verified"] is True


def test_mfa_recovery_code_is_single_use_and_totp_step_cannot_replay(tmp_path, monkeypatch):
    import base64
    import os
    import time
    from worldcore.auth.mfa import MFAManager

    monkeypatch.setenv(
        "WORLDCORE_MFA_ENCRYPTION_KEY",
        base64.urlsafe_b64encode(os.urandom(32)).decode("ascii"),
    )
    auth = AuthService(str(tmp_path / "mfa-recovery.sqlite3"))
    user = auth.register(
        email="recovery@example.com", display_name="Recovery",
        password="a-long-secure-password",
    )
    enrollment = auth.mfa.begin_enrollment(user["user_id"], user["email"])
    secret = base64.b32decode(
        enrollment["secret"] + "=" * (-len(enrollment["secret"]) % 8)
    )
    step = int(time.time()) // 30
    codes = auth.mfa.confirm_enrollment(
        user["user_id"], MFAManager._totp(secret, step), now=step * 30
    )
    first, _ = auth.mfa.create_challenge(user["user_id"], now=step * 30)
    assert auth.mfa.verify_challenge(
        first, MFAManager._totp(secret, step), now=step * 30
    ) is None
    second, _ = auth.mfa.create_challenge(user["user_id"], now=step * 30)
    assert auth.mfa.verify_challenge(second, codes[0], now=step * 30) == user["user_id"]
    third, _ = auth.mfa.create_challenge(user["user_id"], now=step * 30)
    assert auth.mfa.verify_challenge(third, codes[0], now=step * 30) is None


def test_mfa_secret_is_encrypted_at_rest_and_missing_key_fails_closed(tmp_path, monkeypatch):
    import base64
    import os
    import sqlite3
    from worldcore.auth.mfa import MFAConfigurationError

    path = tmp_path / "mfa-encryption.sqlite3"
    monkeypatch.setenv(
        "WORLDCORE_MFA_ENCRYPTION_KEY",
        base64.urlsafe_b64encode(os.urandom(32)).decode("ascii"),
    )
    auth = AuthService(str(path))
    user = auth.register(
        email="encrypted@example.com", display_name="Encrypted",
        password="a-long-secure-password",
    )
    enrollment = auth.mfa.begin_enrollment(user["user_id"], user["email"])
    with sqlite3.connect(path) as db:
        encrypted = db.execute(
            "SELECT pending_secret FROM auth_mfa_accounts WHERE user_id=?",
            (user["user_id"],),
        ).fetchone()[0]
    assert enrollment["secret"].encode() not in encrypted
    monkeypatch.delenv("WORLDCORE_MFA_ENCRYPTION_KEY")
    with pytest.raises(MFAConfigurationError):
        auth.mfa.begin_enrollment(user["user_id"], user["email"])


def test_auth_store_applies_session_mfa_migration_once(tmp_path):
    import sqlite3
    from worldcore.auth.store import AuthStore
    from worldcore.schema_migrations import run_migrations

    path = tmp_path / "auth-schema-migrations.sqlite3"
    AuthStore(path)
    assert run_migrations(path) == []
    with sqlite3.connect(path) as db:
        columns = {row[1] for row in db.execute("PRAGMA table_info(auth_sessions)")}
        applied = db.execute(
            "SELECT version FROM worldcore_schema_migrations ORDER BY version"
        ).fetchall()
    assert "mfa_verified" in columns
    assert applied == [(2,), (3,), (4,)]


def test_disabling_mfa_invalidates_existing_login_challenges(tmp_path, monkeypatch):
    import base64
    import os
    import time
    from worldcore.auth.mfa import MFAManager

    monkeypatch.setenv(
        "WORLDCORE_MFA_ENCRYPTION_KEY",
        base64.urlsafe_b64encode(os.urandom(32)).decode("ascii"),
    )
    auth = AuthService(str(tmp_path / "mfa-disable-challenge.sqlite3"))
    user = auth.register(
        email="disable@example.com", display_name="Disable",
        password="a-long-secure-password",
    )
    enrollment = auth.mfa.begin_enrollment(user["user_id"], user["email"])
    secret = base64.b32decode(
        enrollment["secret"] + "=" * (-len(enrollment["secret"]) % 8)
    )
    auth.mfa.confirm_enrollment(
        user["user_id"], MFAManager._totp(secret, int(time.time()) // 30)
    )
    challenge, _ = auth.mfa.create_challenge(user["user_id"])
    assert auth.mfa.disable(user["user_id"]) is True
    assert auth.mfa.verify_challenge(
        challenge, MFAManager._totp(secret, int(time.time()) // 30 + 1)
    ) is None
