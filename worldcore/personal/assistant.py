"""Provider-neutral AI PERSONAL X request planning.

This service parses a user request and produces a permission-checked action
plan. It intentionally does not execute provider actions; adapters and the
authenticated API layer must perform execution after authorization.
"""
from __future__ import annotations

from dataclasses import dataclass

from worldcore.personal.command_router import ScreenContext, parse_command
from worldcore.personal.dispatcher import ActionPlan, plan_action
from worldcore.personal.policy import PermissionContext, PolicyDecision


@dataclass(frozen=True)
class AssistantResponse:
    status: str
    message: str
    command: str
    plan: ActionPlan
    decision: PolicyDecision


def process_request(
    text: str,
    permissions: PermissionContext,
    *,
    screen: ScreenContext | None = None,
    user_confirmed: bool = False,
) -> AssistantResponse:
    """Parse and authorize a request without performing external side effects.

    `user_confirmed` must only be set by a trusted server-side confirmation
    record bound to the authenticated user and the exact pending action.
    Never pass a raw client boolean directly into this function.
    """
    command = parse_command(text, screen)
    plan, decision = plan_action(
        command,
        permissions,
        user_confirmed=user_confirmed,
    )

    if decision.allowed:
        status = "ready"
        message = "Požadavek je připraven k provedení."
    elif decision.requires_confirmation:
        status = "confirmation_required"
        message = "Před provedením je nutné potvrzení."
    else:
        status = "blocked"
        message = decision.reason

    return AssistantResponse(
        status=status,
        message=message,
        command=command.intent.value,
        plan=plan,
        decision=decision,
    )


__all__ = ["AssistantResponse", "process_request"]
