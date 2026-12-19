"""Fail-closed access policy for the permanently free WORLD CORE X tier.

This policy has no billing, payment, remote licence, or network dependency.
Only feature IDs explicitly included in the Free Core catalogue are allowed.
"""
from __future__ import annotations

from dataclasses import dataclass

from worldcore.commerce_catalog import get_offering


class FreeCorePolicyError(ValueError):
    """Raised when a requested capability is not part of Free Core."""


@dataclass(frozen=True)
class FreeCoreDecision:
    feature_id: str
    allowed: bool
    reason: str


class FreeCoreAccessPolicy:
    """Evaluate feature access using the catalogue's permanent Free Core allowlist."""

    OFFERING_ID = "worldcore.free"

    def __init__(self) -> None:
        offering = get_offering(self.OFFERING_ID)
        if (
            offering is None
            or offering.availability != "available"
            or offering.billing_model != "free"
            or not offering.permanently_free
        ):
            raise FreeCorePolicyError("Free Core catalogue invariants are not satisfied")
        self._features = frozenset(offering.feature_ids)
        if not self._features:
            raise FreeCorePolicyError("Free Core must expose at least one feature")

    @staticmethod
    def _validate_feature_id(feature_id: str) -> str:
        if not isinstance(feature_id, str):
            raise FreeCorePolicyError("feature_id must be a string")
        value = feature_id.strip()
        if not value or len(value) > 160 or any(ch.isspace() for ch in value):
            raise FreeCorePolicyError("feature_id must be a non-empty identifier")
        return value

    def evaluate(self, feature_id: str) -> FreeCoreDecision:
        """Return a deterministic decision; unknown features are denied by default."""
        value = self._validate_feature_id(feature_id)
        if value in self._features:
            return FreeCoreDecision(value, True, "included_in_permanent_free_core")
        return FreeCoreDecision(value, False, "not_in_free_core_allowlist")

    def allows(self, feature_id: str) -> bool:
        """Convenience predicate suitable for UI and service-layer checks."""
        return self.evaluate(feature_id).allowed

    def require_access(self, feature_id: str) -> None:
        """Raise rather than silently granting access to an unlisted feature."""
        decision = self.evaluate(feature_id)
        if not decision.allowed:
            raise FreeCorePolicyError(decision.reason)

    def snapshot(self) -> dict[str, object]:
        """Return a stable read-only-style description for diagnostics and tests."""
        return {
            "offering_id": self.OFFERING_ID,
            "permanently_free": True,
            "billing_required": False,
            "remote_license_required": False,
            "payment_required": False,
            "unknown_features_default_deny": True,
            "features": sorted(self._features),
        }
