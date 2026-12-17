"""Permanent local Free Core entitlements and optional premium feature catalogue.

This module intentionally has no billing, network, expiry, or remote licensing dependency.
Premium activation is not user-selectable; it requires a future trusted server-side grant.
"""
from __future__ import annotations

FREE_FEATURES: tuple[str, ...] = (
    "kernel.core",
    "database.sqlite",
    "tasks.core",
    "ai.local_ollama",
    "ide.dashboard",
    "pico.basic",
    "intelligence.records",
    "intelligence.graph",
    "intelligence.discovery",
    "intelligence.csv_exchange",
)

PREMIUM_FEATURES: tuple[str, ...] = (
    "intelligence.live_connectors",
    "intelligence.semantic_search",
    "intelligence.cross_source_resolution",
    "workspace.team_collaboration",
    "workspace.multi_tenant",
    "execution.hosted_runtime",
    "analytics.advanced",
)

def feature_catalogue() -> dict[str, object]:
    """Return a public description of the permanent Free baseline and optional add-ons."""
    return {
        "tier": "free",
        "free_core": {
            "status": "active",
            "permanent": True,
            "expires": False,
            "features": list(FREE_FEATURES),
        },
        "premium": {
            "status": "optional_not_activated",
            "requires_trusted_grant": True,
            "features": list(PREMIUM_FEATURES),
        },
        "billing_required_for_free": False,
        "remote_license_validation": False,
        "automatic_paid_fallback": False,
    }

def is_feature_enabled(feature_id: str, *, trusted_grants: frozenset[str] = frozenset()) -> bool:
    """Free features are always enabled; unknown and ungranted premium features are denied."""
    if feature_id in FREE_FEATURES:
        return True
    if feature_id in PREMIUM_FEATURES:
        return feature_id in trusted_grants
    return False
