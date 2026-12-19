"""Tests for the AI PERSONAL X request-planning service."""
from worldcore.personal.assistant import process_request
from worldcore.personal.policy import PermissionContext


def test_calendar_request_is_ready_with_read_scope():
    result = process_request(
        "Otevři přehled schůzek",
        PermissionContext(
            user_id="user-1",
            granted_scopes=frozenset({"calendar.read"}),
        ),
    )

    assert result.status == "ready"
    assert result.plan.provider_id == "google_calendar"
    assert result.plan.capability == "calendar.read"


def test_message_request_requires_separate_confirmation():
    result = process_request(
        "Prosím tě, pošli zprávu",
        PermissionContext(
            user_id="user-1",
            granted_scopes=frozenset({"telegram.bot.send"}),
        ),
    )

    assert result.status == "confirmation_required"
    assert result.decision.requires_confirmation
    assert not result.decision.allowed


def test_message_request_is_ready_only_after_trusted_confirmation():
    result = process_request(
        "Prosím tě, pošli zprávu",
        PermissionContext(
            user_id="user-1",
            granted_scopes=frozenset({"telegram.bot.send"}),
        ),
        user_confirmed=True,
    )

    assert result.status == "ready"
    assert result.decision.allowed


def test_missing_permission_blocks_request():
    result = process_request(
        "Otevři přehled schůzek",
        PermissionContext(user_id="user-1"),
    )

    assert result.status == "blocked"
    assert not result.decision.allowed


def test_missing_user_identity_blocks_request():
    result = process_request(
        "Otevři přehled schůzek",
        PermissionContext(user_id=""),
    )

    assert result.status == "blocked"
    assert "identity" in result.decision.reason.lower()


def test_unknown_request_does_not_create_an_action():
    result = process_request(
        "Udělej něco neznámého",
        PermissionContext(user_id="user-1"),
    )

    assert result.status == "blocked"
    assert result.plan.provider_id is None
