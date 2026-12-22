"""Authenticated API integration tests for AI PERSONAL X."""
from fastapi.testclient import TestClient

from worldcore.app import create_app


PASSWORD = "secure-password-long-123"


def account(client: TestClient, email: str) -> dict[str, str]:
    client.post(
        "/auth/register",
        json={"email": email, "display_name": "Personal User", "password": PASSWORD},
    )
    response = client.post(
        "/auth/login", json={"email": email, "password": PASSWORD}
    )
    assert response.status_code == 200
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def test_personal_catalog_requires_account_session_and_lists_provider_boundaries(tmp_path):
    client = TestClient(create_app(tmp_path / "personal-api.sqlite3"))

    assert client.get("/personal/integrations").status_code == 401
    headers = account(client, "user@example.test")
    response = client.get("/personal/integrations", headers=headers)

    assert response.status_code == 200
    body = response.json()
    assert len(body["integrations"]) == 24
    calendar = next(
        item for item in body["integrations"]
        if item["provider_id"] == "google_calendar"
    )
    assert calendar["capabilities"] == ["calendar.read", "calendar.write"]
    assert calendar["connection_status"] == "not_connected"


def test_personal_consent_is_account_scoped_and_never_claims_live_connection(tmp_path):
    client = TestClient(create_app(tmp_path / "personal-consent.sqlite3"))
    first = account(client, "first@example.test")
    second = account(client, "second@example.test")

    denied = client.put(
        "/personal/integrations/google_calendar/consent",
        headers=first,
        json={"scopes": ["calendar.read"], "consent_confirmed": False},
    )
    assert denied.status_code == 400

    coerced = client.put(
        "/personal/integrations/google_calendar/consent",
        headers=first,
        json={"scopes": ["calendar.read"], "consent_confirmed": "true"},
    )
    assert coerced.status_code == 422

    granted = client.put(
        "/personal/integrations/google_calendar/consent",
        headers=first,
        json={"scopes": ["calendar.read"], "consent_confirmed": True},
    )
    assert granted.status_code == 200
    assert granted.json()["connection_status"] == "consented_not_connected"

    first_catalog = client.get("/personal/integrations", headers=first).json()
    second_catalog = client.get("/personal/integrations", headers=second).json()
    first_calendar = next(
        item for item in first_catalog["integrations"]
        if item["provider_id"] == "google_calendar"
    )
    second_calendar = next(
        item for item in second_catalog["integrations"]
        if item["provider_id"] == "google_calendar"
    )
    assert first_calendar["granted_scopes"] == ["calendar.read"]
    assert second_calendar["granted_scopes"] == []

    revoked = client.delete(
        "/personal/integrations/google_calendar/consent", headers=first
    )
    assert revoked.status_code == 200
    assert revoked.json()["revoked_scope_count"] == 1
    first_after_revoke = client.get("/personal/integrations", headers=first).json()
    calendar_after_revoke = next(
        item for item in first_after_revoke["integrations"]
        if item["provider_id"] == "google_calendar"
    )
    assert calendar_after_revoke["connection_status"] == "not_connected"


def test_personal_consent_rejects_unknown_provider_and_unlisted_scope(tmp_path):
    client = TestClient(create_app(tmp_path / "personal-invalid.sqlite3"))
    headers = account(client, "owner@example.test")

    unknown = client.put(
        "/personal/integrations/not-a-provider/consent",
        headers=headers,
        json={"scopes": ["anything"], "consent_confirmed": True},
    )
    assert unknown.status_code == 404

    invalid_scope = client.put(
        "/personal/integrations/google_calendar/consent",
        headers=headers,
        json={"scopes": ["mail.read"], "consent_confirmed": True},
    )
    assert invalid_scope.status_code == 422


def test_personal_assistant_plans_only_with_account_owned_scopes(tmp_path):
    client = TestClient(create_app(tmp_path / "personal-plan.sqlite3"))
    first = account(client, "first@example.test")
    second = account(client, "second@example.test")

    blocked = client.post(
        "/personal/assistant/plan", headers=first, json={"text": "kalendar"}
    )
    assert blocked.status_code == 200
    assert blocked.json()["status"] == "blocked"

    client.put(
        "/personal/integrations/google_calendar/consent",
        headers=first,
        json={"scopes": ["calendar.read"], "consent_confirmed": True},
    )
    allowed = client.post(
        "/personal/assistant/plan", headers=first, json={"text": "kalendar"}
    )
    assert allowed.status_code == 200
    assert allowed.json()["status"] == "ready"
    assert allowed.json()["plan"]["provider_id"] == "google_calendar"
    assert allowed.json()["execution"] == "planning_only_no_provider_action_executed"

    isolated = client.post(
        "/personal/assistant/plan", headers=second, json={"text": "kalendar"}
    )
    assert isolated.json()["status"] == "blocked"


def test_personal_sensitive_action_always_requires_separate_confirmation(tmp_path):
    client = TestClient(create_app(tmp_path / "personal-confirm.sqlite3"))
    headers = account(client, "sender@example.test")

    spoofed = client.post(
        "/personal/assistant/plan",
        headers=headers,
        json={"text": "prosím tě, pošli zprávu", "user_confirmed": True},
    )
    assert spoofed.status_code == 422
    client.put(
        "/personal/integrations/telegram/consent",
        headers=headers,
        json={"scopes": ["telegram.bot.send"], "consent_confirmed": True},
    )

    response = client.post(
        "/personal/assistant/plan",
        headers=headers,
        json={"text": "prosím tě, pošli zprávu"},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "confirmation_required"
    assert response.json()["decision"]["allowed"] is False
    assert response.json()["execution"] == "planning_only_no_provider_action_executed"
