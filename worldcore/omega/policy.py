"""Deterministic deny-by-default policy boundary; no AI-generated policy edits."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from .contracts import Capability, Decision, OperationRequest, PolicyResult


@dataclass(frozen=True, slots=True)
class SecurityConstitution:
    version: str = "1.0.0"
    protected_actions: frozenset[str] = frozenset({
        "change_policy", "change_root_of_trust", "grant_privilege",
        "deploy_security_generation", "export_secret", "disable_audit",
    })
    critical_risk_levels: frozenset[str] = frozenset({"critical", "high"})


class PolicyEngine:
    """Checks every operation at execution time and defaults to DENY."""

    def __init__(self, constitution: SecurityConstitution | None = None) -> None:
        self.constitution = constitution or SecurityConstitution()

    def assess(self, request: OperationRequest, capabilities: tuple[Capability, ...],
               now: datetime | None = None) -> PolicyResult:
        instant = now or datetime.now(timezone.utc)
        if request.action in self.constitution.protected_actions:
            return PolicyResult(Decision.REQUIRE_APPROVAL,
                                "protected operation requires independent approval",
                                self.constitution.version, True)
        if request.risk in self.constitution.critical_risk_levels:
            return PolicyResult(Decision.REQUIRE_APPROVAL,
                                "high-risk operation requires independent approval",
                                self.constitution.version, True)
        for capability in capabilities:
            if capability.permits(request.principal.principal_id,
                                  request.action, request.resource, instant):
                return PolicyResult(Decision.ALLOW, "matching active capability",
                                    self.constitution.version)
        return PolicyResult(Decision.DENY, "no matching active capability",
                            self.constitution.version)
