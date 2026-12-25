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


def test_browser_session_uses_httponly_cookie_and_logout_clears_it(tmp_path):
    client = TestClient(create_app(tmp_path / "browser-session.sqlite3"))
    registered = client.post("/auth/register", json={
        "email": "browser@example.com",
        "display_name": "Browser User",
        "password": "a-long-secure-password",
    })
    assert registered.status_code == 201

    login = client.post("/auth/login", json={
        "email": "browser@example.com",
        "password": "a-long-secure-password",
    })
    assert login.status_code == 200
    cookie = login.cookies.get("worldcore_session")
    assert cookie
    set_cookie = login.headers["set-cookie"].lower()
    assert "httponly" in set_cookie
    assert "samesite=strict" in set_cookie

    # Browser requests authenticate from the HttpOnly cookie without JavaScript
    # reading or persisting the bearer token.
    assert client.get("/auth/me").status_code == 200
    logout = client.post("/auth/logout")
    assert logout.status_code == 200
    assert logout.json() == {"logged_out": True}
    assert client.get("/auth/me").status_code == 401
