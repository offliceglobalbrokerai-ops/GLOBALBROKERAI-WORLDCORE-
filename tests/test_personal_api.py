from fastapi.testclient import TestClient

from worldcore.app import create_app


def _client(database, email="personal@example.com"):
    client = TestClient(create_app(database))
    registered = client.post("/auth/register", json={
        "email": email,
        "display_name": "Personal User",
        "password": "a-long-secure-password",
    })
    assert registered.status_code == 201
    login = client.post("/auth/login", json={
        "email": email,
        "password": "a-long-secure-password",
    })
    assert login.status_code == 200
    client.headers.update({
        "Authorization": f"Bearer {login.json()['access_token']}"
    })
    return client


def test_personal_integration_consent_and_assistant_plan(tmp_path):
    client = _client(tmp_path / "personal-api.sqlite3")
    catalogue = client.get("/personal/integrations")
    assert catalogue.status_code == 200
    calendar = next(
        item for item in catalogue.json()["integrations"]
        if item["provider_id"] == "google_calendar"
    )
    assert calendar["connection_status"] == "not_connected"
    assert calendar["executable"] is False

    consent = client.post(
        "/personal/integrations/google_calendar/consent",
        json={"scopes": ["calendar.read"]},
    )
    assert consent.status_code == 200
    assert consent.json()["consent_status"] == "granted"
    assert consent.json()["connection_status"] == "not_connected"

    planned = client.post("/personal/assistant/plan", json={
        "command": "Otevři přehled schůzek",
    })
    assert planned.status_code == 200
    assert planned.json()["status"] == "ready"
    assert planned.json()["plan"]["provider_id"] == "google_calendar"
    assert planned.json()["execution_status"] == "not_executed"


def test_personal_sensitive_action_requires_one_time_confirmation(tmp_path):
    client = _client(tmp_path / "personal-confirm.sqlite3")
    granted = client.post(
        "/personal/integrations/telegram/consent",
        json={"scopes": ["telegram.bot.send"]},
    )
    assert granted.status_code == 200

    pending = client.post("/personal/assistant/plan", json={
        "command": "Prosím tě, pošli zprávu",
    })
    assert pending.status_code == 200
    assert pending.json()["status"] == "confirmation_required"
    confirmation_id = pending.json()["confirmation_id"]
    assert confirmation_id

    confirmed = client.post("/personal/assistant/confirm", json={
        "confirmation_id": confirmation_id,
    })
    assert confirmed.status_code == 200
    assert confirmed.json()["status"] == "authorized_not_executed"
    assert confirmed.json()["execution_status"] == "not_executed"

    replay = client.post("/personal/assistant/confirm", json={
        "confirmation_id": confirmation_id,
    })
    assert replay.status_code == 404


def test_revoking_integration_consent_invalidates_pending_confirmation(tmp_path):
    client = _client(tmp_path / "personal-revoke.sqlite3")
    client.post(
        "/personal/integrations/telegram/consent",
        json={"scopes": ["telegram.bot.send"]},
    )
    pending = client.post("/personal/assistant/plan", json={
        "command": "Prosím tě, pošli zprávu",
    }).json()
    confirmation_id = pending["confirmation_id"]

    revoked = client.delete("/personal/integrations/telegram/consent")
    assert revoked.status_code == 200
    assert revoked.json()["revoked"] is True
    assert client.post("/personal/assistant/confirm", json={
        "confirmation_id": confirmation_id,
    }).status_code == 404


def test_personal_integration_scopes_are_bounded_by_provider_catalogue(tmp_path):
    client = _client(tmp_path / "personal-scopes.sqlite3")
    unknown = client.post(
        "/personal/integrations/unknown_provider/consent",
        json={"scopes": ["anything.read"]},
    )
    assert unknown.status_code == 404
    invalid = client.post(
        "/personal/integrations/google_calendar/consent",
        json={"scopes": ["mail.read"]},
    )
    assert invalid.status_code == 422


def test_personal_integrations_are_isolated_between_accounts(tmp_path):
    database = tmp_path / "personal-isolation.sqlite3"
    first = _client(database, "first@example.com")
    first.post(
        "/personal/integrations/google_calendar/consent",
        json={"scopes": ["calendar.read"]},
    )
    second = _client(database, "second@example.com")
    integrations = second.get("/personal/integrations").json()["integrations"]
    calendar = next(
        item for item in integrations if item["provider_id"] == "google_calendar"
    )
    assert calendar["consent_status"] == "not_granted"
    assert calendar["granted_scopes"] == []


def test_personal_screen_access_remains_blocked_without_native_consent(tmp_path):
    client = _client(tmp_path / "personal-screen.sqlite3")
    result = client.post("/personal/assistant/plan", json={
        "command": "Co vidíš na obrazovce?",
    })
    assert result.status_code == 200
    assert result.json()["status"] == "blocked"
    assert result.json()["execution_status"] == "not_executed"
