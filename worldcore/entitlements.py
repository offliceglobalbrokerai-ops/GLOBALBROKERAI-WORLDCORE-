"""Operator-managed feature entitlements.

An operator grant enables a feature identifier, but does not prove that its
implementation is complete or production-ready. This module does not implement
billing or customer licensing.
"""
from __future__ import annotations

import os
from collections.abc import Mapping

CORE_FEATURES: tuple[str, ...] = (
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
    "intelligence.live_connectors": ("Live intelligence connectors", "Connect reviewed external sources with consent, rate limits and provenance."),
    "intelligence.semantic_search": ("Semantic search", "Search records using semantic ranking rather than deterministic tag matching."),
    "intelligence.cross_source_resolution": ("Cross-source resolution", "Identify and review possible matches across independently imported sources."),
    "workspace.team_collaboration": ("Team collaboration", "Coordinate shared workspaces, members and team-level permissions."),
    "workspace.multi_tenant": ("Multi-tenant workspaces", "Separate organizations and their data with enforced tenant boundaries."),
    "execution.hosted_runtime": ("Hosted execution", "Run approved workloads on managed infrastructure with explicit cost controls."),
    "analytics.advanced": ("Advanced analytics", "Provide expanded analytics, reporting and configurable monitoring."),
}

# Compatibility alias for existing callers. No features are automatically granted.
FREE_FEATURES = CORE_FEATURES


def trusted_premium_grants(environ: Mapping[str, str] | None = None) -> frozenset[str]:
    """Read explicit operator grants; reject unknown identifiers."""
    source = os.environ if environ is None else environ
    configured = source.get("WORLDCORE_PREMIUM_FEATURES", "")
    requested = {item.strip() for item in configured.split(",") if item.strip()}
    return frozenset(requested.intersection(CORE_FEATURES + PREMIUM_FEATURES))


def is_feature_enabled(feature_id: str, *, trusted_grants: frozenset[str] = frozenset()) -> bool:
    """All feature identifiers require an explicit trusted operator grant."""
    return feature_id in (CORE_FEATURES + PREMIUM_FEATURES) and feature_id in trusted_grants


def feature_catalogue(trusted_grants: frozenset[str] = frozenset()) -> dict[str, object]:
    """Report available identifiers without implying implementation or billing."""
    return {
        "tier": "operator_managed",
        "free_core": {
            "status": "discontinued",
            "permanent": False,
            "expires": False,
            "features": [],
        },
        "core": {
            "status": "operator_managed",
            "features": [
                {"feature_id": feature, "grant_enabled": is_feature_enabled(feature, trusted_grants=trusted_grants)}
                for feature in CORE_FEATURES
            ],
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
            "notice": "An operator grant is not proof of implementation or production readiness.",
        },
        "billing_required_for_free": False,
        "remote_license_validation": False,
        "automatic_paid_fallback": False,
    }
