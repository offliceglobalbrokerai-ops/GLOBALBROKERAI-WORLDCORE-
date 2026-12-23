from worldcore.personal.catalog import PROVIDERS, get_provider
from worldcore.personal.command_router import CommandIntent, parse_command
from worldcore.personal.oauth import (
    create_oauth_attempt, validate_oauth_state, validate_redirect_uri,
)
from worldcore.personal.policy import ActionRisk, PermissionContext, authorize_action
from worldcore.personal.dispatcher import plan_action
from worldcore.personal.vision import ScreenCapture, VisionEngine


def test_catalog_contains_all_24_integrations():
    assert len(PROVIDERS) == 24
    assert get_provider("google_calendar").display_name == "Google Calendar"


def test_czech_command_normalization_and_open_app():
    command = parse_command("Otevři kalendář")
    assert command.intent == CommandIntent.OPEN_APP
    assert command.target == "google_calendar"


def test_calendar_display_phrases_are_recognized():
    command = parse_command("Ukaž kalendář")
    assert command.intent == CommandIntent.SHOW_CALENDAR
    assert command.target == "google_calendar"


def test_calendar_overview_phrase_is_recognized():
    command = parse_command("Otevři přehled schůzek")
    assert command.intent == CommandIntent.SHOW_CALENDAR
    assert command.target == "google_calendar"


def test_full_provider_name_is_recognized():
    command = parse_command("Otevři Google Calendar")
    assert command.intent == CommandIntent.OPEN_APP
    assert command.target == "google_calendar"


def test_explicit_work_prefix_is_detected():
    command = parse_command("Prosím tě, naplánuj cestu")
    assert command.explicit_execute is True
    assert command.requires_confirmation is False


def test_sensitive_action_requires_separate_confirmation():
    command = parse_command("Prosím tě, pošli zprávu")
    scopes = frozenset({"telegram.bot.send"})
    permissions = PermissionContext(user_id="user-1", granted_scopes=scopes)
    plan, decision = plan_action(command, permissions)
    assert plan.status == "blocked"
    assert decision.requires_confirmation

    approved_plan, approved = plan_action(
        command, permissions, user_confirmed=True
    )
    assert approved_plan.status == "ready"
    assert approved.allowed


def test_oauth_attempt_uses_s256_and_random_state():
    attempt = create_oauth_attempt()
    assert attempt.code_challenge_method == "S256"
    assert attempt.state
    assert attempt.code_verifier
    assert validate_oauth_state(attempt.state, attempt.state)
    assert not validate_oauth_state(attempt.state, "wrong")
    assert validate_redirect_uri(
        "https://example.test/callback", "https://example.test/callback"
    )
    assert not validate_redirect_uri(
        "https://example.test/callback", "https://example.test/callback/extra"
    )


def test_dispatcher_blocks_missing_permission():
    command = parse_command("Otevři kalendář")
    plan, decision = plan_action(command, PermissionContext(user_id="user-1"))
    assert plan.status == "blocked"
    assert not decision.allowed


def test_vision_requires_consent():
    class EmptyOCR:
        def extract_text(self, image, mime_type):
            return []

    engine = VisionEngine(EmptyOCR())
    capture = ScreenCapture(
        image=b"image", mime_type="image/png", user_id="user-1",
        user_consented=False, session_active=True,
    )
    try:
        engine.analyze(capture)
    except PermissionError:
        pass
    else:
        raise AssertionError("Expected screen consent enforcement")
