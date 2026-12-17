"""Permanent local Free Core entitlements and optional Premium feature catalogue.

Premium grants are read only from trusted server configuration. No request parameter,
client-side value, billing callback, or remote licensing service can activate a feature.
"""
from __future__ import annotations

import os
from collections.abc import Mapping

FREE_FEATURES: tuple[str, ...] = (
    "kernel.core", "database.sqlite", "tasks.core", "ai.local_ollama",
    "ide.dashboard", "pico.basic", "intelligence.records", "intelligence.graph",
    "intelligence.discovery", "intelligence.csv_exchange",
)

PREMIUM_FEATURES: tuple[str, ...] = (
    "intelligence.live_connectors", "intelligence.semantic_search",
    "intelligence.cross_source_resolution", "workspace.team_collaboration",
    "workspace.multi_tenant", "execution.hosted_runtime", "analytics.advanced",
)


def trusted_premium_grants(environ: Mapping[str, str] | None = None) -> frozenset[str]:
    """Read an administrator-controlled allowlist and ignore unknown identifiers."""
    source = os.environ if environ is None else environ
    configured = source.get("WORLDCORE_PREMIUM_FEATURES", "")
    requested = {item.strip() for item in configured.split(",") if item.strip()}
    return frozenset(requested.intersection(PREMIUM_FEATURES))


def is_feature_enabled(feature_id: str, *, trusted_grants: frozenset[str] = frozenset()) -> bool:
    """Free features are permanent; Premium requires an explicit trusted grant."""
    if feature_id in FREE_FEATURES:
        return True
    if feature_id in PREMIUM_FEATURES:
        return feature_id in trusted_grants
    return False


def feature_catalogue(trusted_grants: frozenset[str] = frozenset()) -> dict[str, object]:
    """Return public product entitlements without exposing grant secrets."""
    return {
        "tier": "free",
        "free_core": {
            "status": "active", "permanent": True, "expires": False,
            "features": list(FREE_FEATURES),
        },
        "premium": {
            "status": "partially_activated" if trusted_grants else "optional_not_activated",
            "requires_trusted_grant": True,
            "features": [
                {"feature_id": feature, "enabled": is_feature_enabled(feature, trusted_grants=trusted_grants)}
                for feature in PREMIUM_FEATURES
            ],
        },
        "billing_required_for_free": False,
        "remote_license_validation": False,
        "automatic_paid_fallback": False,
    }
