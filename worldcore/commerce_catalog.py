"""Provider-neutral product catalogue for WORLDCORE.

Catalogue presence is not proof of implementation readiness. Only offerings explicitly
marked available may be represented as sellable. The Free Core is permanently free.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Literal

Availability = Literal["available", "planned", "beta", "retired"]
BillingModel = Literal["free", "subscription", "usage", "contract", "transaction"]


@dataclass(frozen=True)
class Offering:
    offering_id: str
    name: str
    category: str
    availability: Availability
    billing_model: BillingModel
    audience: tuple[str, ...]
    description: str
    feature_ids: tuple[str, ...] = ()
    permanently_free: bool = False


_OFFERINGS: tuple[Offering, ...] = (
    Offering(
        offering_id="worldcore.free",
        name="WORLD CORE X Free Core",
        category="platform",
        availability="available",
        billing_model="free",
        audience=("individuals", "businesses", "developers"),
        description="Permanent local-first core with no billing or remote licence requirement.",
        feature_ids=("kernel.core", "database.sqlite", "tasks.core", "ai.local_ollama",
                     "ide.dashboard", "pico.basic", "intelligence.records",
                     "intelligence.graph", "intelligence.discovery",
                     "intelligence.csv_exchange"),
        permanently_free=True,
    ),
    Offering(
        offering_id="workspace.personal",
        name="Personal Workspace",
        category="workspace",
        availability="planned",
        billing_model="subscription",
        audience=("individuals", "professionals"),
        description="Advanced personal workspace capabilities; the basic local-first workspace remains part of Free Core.",
        feature_ids=("workspace.personal_plus",),
    ),
    Offering(
        offering_id="pico.intelligence",
        name="PICO Intelligence",
        category="analytics",
        availability="planned",
        billing_model="subscription",
        audience=("individuals", "businesses", "enterprises"),
        description="Expanded analytics, reporting and monitoring beyond the current basic PICO capability.",
        feature_ids=("analytics.advanced",),
    ),
    Offering(
        offering_id="workspace.business",
        name="Business Workspace",
        category="workspace",
        availability="planned",
        billing_model="subscription",
        audience=("small_businesses", "mid_market", "enterprises"),
        description="Organization collaboration, governance and tenant-aware business workflows.",
        feature_ids=("workspace.team_collaboration", "workspace.multi_tenant"),
    ),
    Offering(
        offering_id="ai.orchestration",
        name="AI Orchestration",
        category="ai",
        availability="planned",
        billing_model="usage",
        audience=("developers", "businesses", "platforms"),
        description="Managed AI workloads, provider integrations, usage metering and cost controls.",
        feature_ids=("execution.hosted_runtime",),
    ),
    Offering(
        offering_id="integration.api",
        name="Global API and Integrations",
        category="integration",
        availability="planned",
        billing_model="usage",
        audience=("developers", "software_platforms", "enterprises"),
        description="Versioned APIs, reviewed connectors, webhooks and per-tenant integration controls.",
    ),
    Offering(
        offering_id="marketplace.plugins",
        name="Plugin Marketplace",
        category="marketplace",
        availability="planned",
        billing_model="transaction",
        audience=("developers", "businesses", "software_platforms"),
        description="Reviewed plugin discovery, publisher lifecycle, licensing and transaction settlement.",
    ),
    Offering(
        offering_id="intelligence.global-trade",
        name="Global Trade Intelligence",
        category="intelligence",
        availability="planned",
        billing_model="subscription",
        audience=("manufacturers", "traders", "logistics", "enterprises"),
        description="Trade, supplier and market intelligence subject to source rights and jurisdictional review.",
    ),
    Offering(
        offering_id="jurisdiction.compliance",
        name="Jurisdiction and Compliance Packs",
        category="governance",
        availability="planned",
        billing_model="contract",
        audience=("businesses", "enterprises", "institutions", "software_platforms"),
        description="Reviewed regional configuration packs for localization, data protection and jurisdiction-specific requirements.",
        feature_ids=("governance.jurisdiction_packs",),
    ),
    Offering(
        offering_id="enterprise.governance",
        name="Enterprise Governance",
        category="enterprise",
        availability="planned",
        billing_model="contract",
        audience=("large_enterprises", "institutions"),
        description="Enterprise administration, audit, support commitments and deployment controls.",
    ),
    Offering(
        offering_id="platform.white-label",
        name="White-label and Platform Partnerships",
        category="partnerships",
        availability="planned",
        billing_model="contract",
        audience=("software_platforms", "enterprises", "institutions", "partners"),
        description="Partner deployments, approved branding options and platform integration agreements.",
        feature_ids=("platform.white_label",),
    ),
)


def list_offerings(*, include_retired: bool = False) -> list[dict[str, object]]:
    """Return a stable, JSON-compatible catalogue without exposing mutable internals."""
    rows = _OFFERINGS if include_retired else tuple(x for x in _OFFERINGS if x.availability != "retired")
    return [asdict(item) for item in rows]


def get_offering(offering_id: str) -> Offering | None:
    """Find an offering by its stable identifier."""
    return next((item for item in _OFFERINGS if item.offering_id == offering_id), None)


def require_sellable(offering_id: str) -> Offering:
    """Reject planned/beta/retired catalogue entries from checkout or sales flows."""
    offering = get_offering(offering_id)
    if offering is None:
        raise KeyError("Unknown offering")
    if offering.availability != "available":
        raise ValueError("Offering is not approved for sale")
    return offering


def free_core_invariants() -> dict[str, bool]:
    """Expose the commercial invariants that future billing code must preserve."""
    free = get_offering("worldcore.free")
    return {
        "exists": free is not None,
        "permanently_free": bool(free and free.permanently_free),
        "billing_model_is_free": bool(free and free.billing_model == "free"),
        "remote_license_required": False,
        "payment_required": False,
        "premium_cancellation_can_disable_free_core": False,
    }
