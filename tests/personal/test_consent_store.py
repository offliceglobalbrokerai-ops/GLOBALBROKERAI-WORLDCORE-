from pathlib import Path

import pytest

from worldcore.auth import AuthService
from worldcore.personal.consent_store import PersonalConsentStore


def create_user(database_path: Path, email: str) -> str:
    auth = AuthService(str(database_path))
    return str(
        auth.register(
            email=email,
            display_name="Personal User",
            password="secure-password-long-123",
        )["user_id"]
    )


def test_scopes_are_persisted_and_isolated_per_account(tmp_path):
    database = tmp_path / "personal.sqlite3"
    first_user = create_user(database, "first@example.test")
    second_user = create_user(database, "second@example.test")
    store = PersonalConsentStore(database)

    granted = store.grant_scopes(
        first_user, "google_calendar", ["calendar.read", "calendar.write"]
    )

    assert granted == ("calendar.read", "calendar.write")
    assert store.list_grants(first_user) == {
        "google_calendar": ("calendar.read", "calendar.write")
    }
    assert store.scopes_for_user(first_user) == frozenset(
        {"calendar.read", "calendar.write"}
    )
    assert store.list_grants(second_user) == {}
    assert store.scopes_for_user(second_user) == frozenset()


def test_regrant_is_idempotent_and_revoke_is_account_scoped(tmp_path):
    database = tmp_path / "personal.sqlite3"
    first_user = create_user(database, "first@example.test")
    second_user = create_user(database, "second@example.test")
    store = PersonalConsentStore(database)
    store.grant_scopes(first_user, "gmail", ["mail.read"])
    store.grant_scopes(second_user, "gmail", ["mail.read"])

    store.grant_scopes(first_user, "gmail", ["mail.read"])
    assert store.revoke_provider(first_user, "gmail") == 1
    assert store.list_grants(first_user) == {}
    assert store.list_grants(second_user) == {"gmail": ("mail.read",)}


@pytest.mark.parametrize(
    ("provider_id", "scopes"),
    [
        ("unknown_provider", ["anything.read"]),
        ("google_calendar", ["mail.read"]),
        ("google_calendar", []),
        ("google_calendar", ["calendar.read", "calendar.read"]),
    ],
)
def test_invalid_provider_scope_grants_are_rejected(tmp_path, provider_id, scopes):
    database = tmp_path / "personal.sqlite3"
    user_id = create_user(database, "user@example.test")
    store = PersonalConsentStore(database)

    with pytest.raises(ValueError):
        store.grant_scopes(user_id, provider_id, scopes)


def test_scope_grants_require_a_valid_account_identity(tmp_path):
    database = tmp_path / "personal.sqlite3"
    create_user(database, "user@example.test")
    store = PersonalConsentStore(database)

    with pytest.raises(ValueError, match="user_id"):
        store.list_grants("")

    with pytest.raises(ValueError, match="provider"):
        store.revoke_provider("missing-user", "")
