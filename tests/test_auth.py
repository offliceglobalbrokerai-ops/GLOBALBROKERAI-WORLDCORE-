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



def test_auth_service_supports_in_memory_database_across_connections():
    auth = AuthService(":memory:")
    user = auth.register(
        email="memory@example.com",
        display_name="Memory",
        password="a-long-secure-password",
    )
    logged_in = auth.login(email="memory@example.com", password="a-long-secure-password")
    assert logged_in is not None
    _, token = logged_in
    assert auth.authenticate(token)["user_id"] == user["user_id"]


def test_password_reset_is_atomic_and_revokes_all_sessions(tmp_path):
    auth = AuthService(str(tmp_path / "atomic-reset.sqlite3"))
    user = auth.register(email="atomic@example.com", display_name="Atomic", password="old-long-password")
    _, session_a = auth.login(email="atomic@example.com", password="old-long-password")
    _, session_b = auth.login(email="atomic@example.com", password="old-long-password")
    reset_token = auth.issue_password_reset("atomic@example.com")
    assert auth.reset_password(reset_token, "new-long-password")
    assert auth.authenticate(session_a) is None
    assert auth.authenticate(session_b) is None
    assert auth.login(email="atomic@example.com", password="new-long-password") is not None
    assert not auth.reset_password(reset_token, "another-new-password")
