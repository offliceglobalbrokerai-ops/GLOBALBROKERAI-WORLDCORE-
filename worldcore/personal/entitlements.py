"""Transparent AI PERSONAL X plan entitlements.

FREE is permanent and has no numeric quota for local actions or navigation.
Paid external providers are never silently charged by this module: a separate,
explicitly accepted quote is required before a billable external operation.
This module does not process payments or impose compute/provider quotas.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class PlanTier(StrEnum):
    FREE = "free"
    PRO = "pro"
    BUSINESS = "business"


@dataclass(frozen=True)
class PlanDefinition:
    tier: PlanTier
    price_minor: int | None
    currency: str
    permanent: bool
    features: frozenset[str]
    unlimited_local_actions: bool = True
    unlimited_module_navigation: bool = True


@dataclass(frozen=True)
class AccessDecision:
    allowed: bool
    reason: str


@dataclass(frozen=True)
class ExternalCostQuote:
    provider: str
    description: str
    amount_minor: int
    currency: str

    def __post_init__(self) -> None:
        if not self.provider.strip():
            raise ValueError("Provider is required.")
        if not self.description.strip():
            raise ValueError("Cost description is required.")
        if self.amount_minor < 0:
            raise ValueError("Quoted amount cannot be negative.")
        if len(self.currency) != 3 or not self.currency.isalpha():
            raise ValueError("Currency must be a three-letter code.")


# Prices for paid tiers are intentionally unset until the commercial offer is
# approved. FREE is a permanent zero-price plan, not a time-limited trial.
PLANS: dict[PlanTier, PlanDefinition] = {
    PlanTier.FREE: PlanDefinition(
        tier=PlanTier.FREE,
        price_minor=0,
        currency="EUR",
        permanent=True,
        features=frozenset({
            "assistant.basic",
            "voice.basic",
            "calendar.basic",
            "documents.basic",
            "math.basic",
            "security.basic",
            "localization",
            "data.export",
            "integrations.manage",
        }),
    ),
    PlanTier.PRO: PlanDefinition(
        tier=PlanTier.PRO,
        price_minor=None,  # Commercial price is not configured.
        currency="EUR",
        permanent=False,
        features=frozenset({
            "assistant.basic",
            "assistant.advanced",
            "voice.basic",
            "voice.advanced",
            "calendar.basic",
            "calendar.advanced",
            "documents.basic",
            "documents.advanced",
            "math.basic",
            "math.advanced",
            "analytics.advanced",
            "memory.advanced",
            "automation.advanced",
            "security.basic",
            "localization",
            "data.export",
            "integrations.manage",
        }),
    ),
    PlanTier.BUSINESS: PlanDefinition(
        tier=PlanTier.BUSINESS,
        price_minor=None,  # Commercial price is not configured; never imply free.
        currency="EUR",
        permanent=False,
        features=frozenset({
            "assistant.basic",
            "assistant.advanced",
            "voice.basic",
            "voice.advanced",
            "calendar.basic",
            "calendar.advanced",
            "documents.basic",
            "documents.advanced",
            "math.basic",
            "math.advanced",
            "analytics.advanced",
            "memory.advanced",
            "automation.advanced",
            "security.basic",
            "security.business",
            "localization",
            "data.export",
            "integrations.manage",
            "team.workspace",
            "team.roles",
            "audit.log",
            "business.integrations",
        }),
    ),
}


def get_plan(tier: PlanTier | str) -> PlanDefinition:
    """Return a known plan; reject unknown tiers rather than guessing."""
    try:
        normalized = tier if isinstance(tier, PlanTier) else PlanTier(tier)
    except ValueError as exc:
        raise ValueError(f"Unknown plan tier: {tier!r}") from exc
    return PLANS[normalized]


def authorize_feature(tier: PlanTier | str, feature: str) -> AccessDecision:
    """Check a named feature without applying action-count or click-count caps."""
    if not feature.strip():
        return AccessDecision(False, "Feature name is required.")
    plan = get_plan(tier)
    if feature in plan.features:
        return AccessDecision(True, "Feature is included in the selected plan.")
    return AccessDecision(False, "Feature is not included in the selected plan.")


def authorize_local_action(tier: PlanTier | str) -> AccessDecision:
    """Local navigation and basic local actions have no numeric plan quota."""
    plan = get_plan(tier)
    if plan.unlimited_local_actions and plan.unlimited_module_navigation:
        return AccessDecision(True, "Local actions and module navigation are not quota-limited.")
    return AccessDecision(False, "Local action access is disabled.")


def authorize_external_cost(
    quote: ExternalCostQuote,
    *,
    user_accepted: bool,
) -> AccessDecision:
    """Require explicit acceptance for every billable external operation."""
    if not user_accepted:
        return AccessDecision(
            False,
            "Explicit user acceptance of the displayed external cost is required.",
        )
    return AccessDecision(True, "The quoted external cost was explicitly accepted.")
