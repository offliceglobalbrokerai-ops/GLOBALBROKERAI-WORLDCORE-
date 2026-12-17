"""Permanent local Free Core entitlements and optional Premium feature catalogue.

A grant means that an operator has enabled an entitlement identifier. It does not
mean that the corresponding Premium service has been implemented or is production-ready.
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

PREMIUM_FEATURE_DETAILS: dict[str, tuple[str, str]] = {
    "intelligence.live_connectors": (
        "Live intelligence connectors",
        "Connect reviewed external sources with consent, rate limits and provenance.",
    ),
    "intelligence.semantic_search": (
        "Semantic search",
        "Search records using semantic ranking rather than deterministic tag matching.",
    ),
    "intelligence.cross_source_resolution": (
        "Cross-source resolution",
        "Identify and review possible matches across independently imported sources.",
    ),
    "workspace.team_collaboration": (
        "Team collaboration",
        "Coordinate shared workspaces, members and team-level permissions.",
    ),
    "workspace.multi_tenant": (
        "Multi-tenant workspaces",
        "Separate organizations and their data with enforced tenant boundaries.",
    ),
    "execution.hosted_runtime": (
        "Hosted execution",
        "Run approved workloads on managed infrastructure with explicit cost controls.",
    ),
    "analytics.advanced": (
        "Advanced analytics",
        "Provide expanded analytics, reporting and configurable monitoring.",
    ),
}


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
    """Return product entitlements while distinguishing grants from implementation."""
    return {
        "tier": "free",
        "free_core": {
            "status": "active", "permanent": True, "expires": False,
            "features": list(FREE_FEATURES),
        },
        "premium": {
            "status": "partially_granted" if trusted_grants else "optional_not_granted",
            "requires_trusted_grant": True,
            "features": [
                {
                    "feature_id": feature,
                    "title": PREMIUM_FEATURE_DETAILS[feature][0],
                    "description": PREMIUM_FEATURE_DETAILS[feature][1],
                    "grant_enabled": is_feature_enabled(feature, trusted_grants=trusted_grants),
                    "implementation_status": "planned",
                }
                for feature in PREMIUM_FEATURES
            ],
            "notice": "A grant is not proof that the service is implemented or production-ready.",
        },
        "billing_required_for_free": False,
        "remote_license_validation": False,
        "automatic_paid_fallback": False,
    }
