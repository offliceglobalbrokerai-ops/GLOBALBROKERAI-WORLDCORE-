"""Safe command-to-integration planning; provider actions remain adapter-owned."""
from __future__ import annotations

from dataclasses import dataclass

from worldcore.personal.catalog import get_provider
from worldcore.personal.command_router import AssistantCommand, CommandIntent
from worldcore.personal.policy import (
    ActionRisk, PermissionContext, PolicyDecision, authorize_action,
)


@dataclass(frozen=True)
class ActionPlan:
    intent: str
    provider_id: str | None
    capability: str | None
    risk: ActionRisk
    requires_confirmation: bool
    status: str
    explanation: str


_INTENT_MAP = {
    CommandIntent.SHOW_CALENDAR: ("google_calendar", "calendar.read", ActionRisk.READ_ONLY),
    CommandIntent.PLAN_TRIP: ("google_maps", "maps.search", ActionRisk.READ_ONLY),
    CommandIntent.SEND_MESSAGE: ("telegram", "telegram.bot.send", ActionRisk.SENSITIVE),
    CommandIntent.PLAY_MUSIC: ("spotify", "music.playback", ActionRisk.REVERSIBLE),
    CommandIntent.READ_DOCUMENT: ("pdf_reader", "document.extract", ActionRisk.READ_ONLY),
}


def plan_action(
    command: AssistantCommand,
    permissions: PermissionContext,
    *,
    user_confirmed: bool = False,
) -> tuple[ActionPlan, PolicyDecision]:
    provider_id = command.target
    capability = None
    risk = ActionRisk.READ_ONLY

    if command.intent == CommandIntent.OPEN_APP:
        if provider_id is None:
            return _blocked(command, "Application was not identified.")
        try:
            get_provider(provider_id)
        except KeyError:
            return _blocked(command, "Application is not in the approved catalogue.")
        capability = "app.open"
        risk = ActionRisk.REVERSIBLE
    elif command.intent in _INTENT_MAP:
        provider_id, capability, risk = _INTENT_MAP[command.intent]
    elif command.intent == CommandIntent.SCREEN_QUESTION:
        decision = authorize_action(
            ActionRisk.READ_ONLY, permissions, needs_screen=True
        )
        return ActionPlan(
            command.intent.value, None, "screen.read", risk, False,
            "ready" if decision.allowed else "blocked", decision.reason,
        ), decision
    elif command.intent == CommandIntent.SPLIT_SCREEN:
        decision = authorize_action(
            ActionRisk.REVERSIBLE, permissions, needs_app_control=True
        )
        return ActionPlan(
            command.intent.value, None, "window.split", ActionRisk.REVERSIBLE, False,
            "ready" if decision.allowed else "blocked", decision.reason,
        ), decision
    else:
        return _blocked(command, "Command is not recognized or has no configured action.")

    decision = authorize_action(
        risk,
        permissions,
        frozenset({capability}),
        needs_app_control=command.intent == CommandIntent.OPEN_APP,
        user_confirmed=user_confirmed,
    )

    # "Prosím tě" authorizes the planning/work request, not sensitive side effects.
    needs_explicit_confirmation = (
        risk in {ActionRisk.SENSITIVE, ActionRisk.IRREVERSIBLE}
        or (command.requires_confirmation and not command.explicit_execute)
    )
    if needs_explicit_confirmation and not user_confirmed:
        decision = PolicyDecision(
            False, True, "Explicit user confirmation is required before this action."
        )

    plan = ActionPlan(
        command.intent.value,
        provider_id,
        capability,
        risk,
        decision.requires_confirmation,
        "ready" if decision.allowed else "blocked",
        decision.reason,
    )
    return plan, decision


def _blocked(
    command: AssistantCommand, reason: str
) -> tuple[ActionPlan, PolicyDecision]:
    decision = PolicyDecision(False, False, reason)
    return ActionPlan(
        command.intent.value, None, None, ActionRisk.READ_ONLY, False, "blocked", reason
    ), decision
