"""Fail-closed authorization policy for assistant actions."""
from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class ActionRisk(StrEnum):
    READ_ONLY = "read_only"
    REVERSIBLE = "reversible"
    SENSITIVE = "sensitive"
    IRREVERSIBLE = "irreversible"


@dataclass(frozen=True)
class PermissionContext:
    user_id: str
    granted_scopes: frozenset[str] = frozenset()
    screen_allowed: bool = False
    app_control_allowed: bool = False


@dataclass(frozen=True)
class PolicyDecision:
    allowed: bool
    requires_confirmation: bool
    reason: str


def authorize_action(
    risk: ActionRisk,
    context: PermissionContext,
    required_scopes: frozenset[str] = frozenset(),
    *,
    needs_screen: bool = False,
    needs_app_control: bool = False,
    user_confirmed: bool = False,
) -> PolicyDecision:
    if not context.user_id.strip():
        return PolicyDecision(False, False, "User identity is required.")
    missing = required_scopes - context.granted_scopes
    if missing:
        return PolicyDecision(False, False, "Required permission scope is missing.")
    if needs_screen and not context.screen_allowed:
        return PolicyDecision(False, False, "Screen access was not granted.")
    if needs_app_control and not context.app_control_allowed:
        return PolicyDecision(False, False, "App control was not granted.")
    if risk in {ActionRisk.SENSITIVE, ActionRisk.IRREVERSIBLE} and not user_confirmed:
        return PolicyDecision(False, True, "Explicit confirmation is required.")
    return PolicyDecision(True, False, "Policy checks passed.")
