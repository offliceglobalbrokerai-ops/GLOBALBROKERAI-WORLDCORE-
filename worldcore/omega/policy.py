"""Deterministic deny-by-default policy boundary; no AI-generated policy edits."""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone

from .authority import ApprovalDecision, ApprovalQuorum, ApprovalVote
from .contracts import Capability, Decision, OperationRequest, PolicyResult
from .revocation import RevocationRegistry


@dataclass(frozen=True, slots=True)
class SecurityConstitution:
    version: str = "1.0.0"
    protected_actions: frozenset[str] = frozenset({
        "change_policy", "change_root_of_trust", "grant_privilege",
        "deploy_security_generation", "export_secret", "disable_audit",
    })
    critical_risk_levels: frozenset[str] = frozenset({"critical", "high"})


def operation_digest(request: OperationRequest, policy_version: str) -> str:
    """Return a canonical digest binding approvals to this exact operation."""
    try:
        canonical = json.dumps(
            {
                "schema": "omega-operation-v1",
                "policy_version": policy_version,
                "request_id": request.request_id,
                "principal": {
                    "principal_id": request.principal.principal_id,
                    "kind": request.principal.kind,
                    "roles": sorted(request.principal.roles),
                },
                "action": request.action,
                "resource": request.resource,
                "risk": request.risk,
                "context": request.context,
            },
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise ValueError("operation context must be JSON-serializable") from exc
    return "sha256:" + hashlib.sha256(canonical).hexdigest()


class PolicyEngine:
    """Checks capabilities first; sensitive operations additionally require quorum."""

    def __init__(
        self,
        constitution: SecurityConstitution | None = None,
        revocations: RevocationRegistry | None = None,
    ) -> None:
        self.constitution = constitution or SecurityConstitution()
        self.revocations = revocations

    def _has_capability(
        self,
        request: OperationRequest,
        capabilities: tuple[Capability, ...],
        instant: datetime,
    ) -> bool:
        for capability in capabilities:
            if self.revocations is not None and self.revocations.is_revoked(
                capability.capability_id
            ):
                continue
            if capability.permits(
                request.principal.principal_id,
                request.action,
                request.resource,
                instant,
            ):
                return True
        return False

    def assess(
        self,
        request: OperationRequest,
        capabilities: tuple[Capability, ...],
        now: datetime | None = None,
    ) -> PolicyResult:
        instant = now or datetime.now(timezone.utc)
        if instant.tzinfo is None:
            return PolicyResult(
                Decision.DENY, "evaluation time must be timezone-aware",
                self.constitution.version,
            )
        if not self._has_capability(request, capabilities, instant):
            return PolicyResult(
                Decision.DENY, "no matching active capability",
                self.constitution.version,
            )
        if request.action in self.constitution.protected_actions:
            return PolicyResult(
                Decision.REQUIRE_APPROVAL,
                "protected operation requires independent approval",
                self.constitution.version,
                True,
            )
        if request.risk in self.constitution.critical_risk_levels:
            return PolicyResult(
                Decision.REQUIRE_APPROVAL,
                "high-risk operation requires independent approval",
                self.constitution.version,
                True,
            )
        return PolicyResult(
            Decision.ALLOW, "matching active capability", self.constitution.version
        )

    def assess_with_approval(
        self,
        request: OperationRequest,
        capabilities: tuple[Capability, ...],
        quorum: ApprovalQuorum,
        votes: tuple[ApprovalVote, ...],
        now: datetime | None = None,
    ) -> PolicyResult:
        """Allow a sensitive operation only after capability AND exact-request quorum."""
        instant = now or datetime.now(timezone.utc)
        initial = self.assess(request, capabilities, instant)
        if initial.decision != Decision.REQUIRE_APPROVAL:
            return initial
        digest = operation_digest(request, self.constitution.version)
        decision = quorum.evaluate(digest, votes, instant)
        if decision == ApprovalDecision.APPROVED:
            return PolicyResult(
                Decision.ALLOW,
                "active capability and independent approval quorum verified",
                self.constitution.version,
            )
        if decision == ApprovalDecision.REJECTED:
            return PolicyResult(
                Decision.DENY, "an independent authority rejected the operation",
                self.constitution.version,
            )
        return PolicyResult(
            Decision.REQUIRE_APPROVAL, "independent approval quorum is incomplete or invalid",
            self.constitution.version, True,
        )
