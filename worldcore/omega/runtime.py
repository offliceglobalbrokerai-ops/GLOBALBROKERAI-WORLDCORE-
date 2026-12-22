"""OMEGA's leadership and orchestration surface; execution remains external."""

from __future__ import annotations

from dataclasses import dataclass
from .contracts import Capability, OperationRequest, PolicyResult
from .policy import PolicyEngine


@dataclass(frozen=True, slots=True)
class OmegaStatus:
    identity: str = "OMEGA-OMNISHIELD-GENESIS"
    role: str = "CENTRAL_SECURITY_DIRECTOR"
    operational_lifetime_years: int = 15
    g50_status: str = "G50_NOT_PROVEN"


class OmegaDirector:
    """Central security coordinator, never a self-authorizing execution engine."""

    def __init__(self, policy: PolicyEngine | None = None) -> None:
        self.status = OmegaStatus()
        self.policy = policy or PolicyEngine()

    def assess(self, request: OperationRequest,
               capabilities: tuple[Capability, ...]) -> PolicyResult:
        return self.policy.assess(request, capabilities)

    def observe(self, event: dict[str, object]) -> dict[str, object]:
        # Observation is deliberately side-effect free in the foundation release.
        return {"accepted": True, "event_type": str(event.get("type", "unknown")),
                "authority": self.status.identity}

    def propose(self, change: dict[str, object]) -> dict[str, object]:
        # Proposals are records only. This class cannot deploy or alter policy.
        return {"state": "PROPOSED", "change": change,
                "approval_required": True, "authority": self.status.identity}
