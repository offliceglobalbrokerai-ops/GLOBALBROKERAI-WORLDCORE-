"""WORLDCORE's bounded continuous-evolution control plane.

The engine coordinates observations and improvement proposals. It does not execute
generated code, access the public internet by itself, or deploy production changes.
Those capabilities must be supplied by separately configured adapters and policy gates.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import Enum
from threading import RLock
from typing import Iterable
from uuid import uuid4


class EvolutionStatus(str, Enum):
    PROPOSED = "proposed"
    REJECTED = "rejected"
    APPROVED = "approved"
    VERIFIED = "verified"
    DEPLOYED = "deployed"
    ROLLED_BACK = "rolled_back"


class EvolutionScope(str, Enum):
    OBSERVABILITY = "observability"
    CONFIGURATION = "configuration"
    PERFORMANCE = "performance"
    INTEGRATION = "integration"
    SECURITY = "security"
    KERNEL_CODE = "kernel_code"
    ACCESS_CONTROL = "access_control"
    DOCUMENTATION = "documentation"


@dataclass(frozen=True)
class EvolutionProposal:
    proposal_id: str
    source: str
    scope: EvolutionScope
    summary: str
    evidence: tuple[str, ...] = ()
    expected_benefit: str = ""
    risk: str = "unknown"
    status: EvolutionStatus = EvolutionStatus.PROPOSED
    created_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())
    reviewed_by: str | None = None
    review_note: str | None = None


@dataclass(frozen=True)
class EvolutionPolicy:
    """Allow-list and guardrails for proposal creation and review."""

    allowed_sources: frozenset[str] = frozenset({
        "kernel_observer",
        "security_monitor",
        "performance_monitor",
        "test_analyzer",
        "integration_analyzer",
        "research_agent",
        "human_operator",
    })
    max_summary_length: int = 2000
    max_evidence_items: int = 20
    max_evidence_length: int = 1000
    max_proposals: int = 1000
    human_review_scopes: frozenset[EvolutionScope] = frozenset({
        EvolutionScope.SECURITY,
        EvolutionScope.KERNEL_CODE,
        EvolutionScope.ACCESS_CONTROL,
    })


class EvolutionEngine:
    """Thread-safe proposal registry; no proposal is executable by itself."""

    def __init__(self, policy: EvolutionPolicy | None = None) -> None:
        self.policy = policy or EvolutionPolicy()
        self._proposals: dict[str, EvolutionProposal] = {}
        self._lock = RLock()

    def propose(
        self,
        *,
        source: str,
        scope: EvolutionScope,
        summary: str,
        evidence: Iterable[str] = (),
        expected_benefit: str = "",
        risk: str = "unknown",
    ) -> EvolutionProposal:
        if source not in self.policy.allowed_sources:
            raise PermissionError("evolution proposal source is not authorized")
        if not isinstance(scope, EvolutionScope):
            raise ValueError("scope must be a recognized EvolutionScope")
        if not isinstance(summary, str) or not summary.strip():
            raise ValueError("summary must be non-empty")
        if len(summary) > self.policy.max_summary_length:
            raise ValueError("summary exceeds the configured limit")
        if len(expected_benefit) > self.policy.max_summary_length or len(risk) > 200:
            raise ValueError("proposal metadata exceeds the configured limit")
        evidence_items = tuple(evidence)
        if len(evidence_items) > self.policy.max_evidence_items:
            raise ValueError("too many evidence items")
        if any(
            not isinstance(item, str) or len(item) > self.policy.max_evidence_length
            for item in evidence_items
        ):
            raise ValueError("evidence items must be bounded strings")

        proposal = EvolutionProposal(
            proposal_id=str(uuid4()),
            source=source,
            scope=scope,
            summary=summary.strip(),
            evidence=evidence_items,
            expected_benefit=expected_benefit,
            risk=risk,
        )
        with self._lock:
            if len(self._proposals) >= self.policy.max_proposals:
                raise RuntimeError("evolution proposal capacity reached")
            self._proposals[proposal.proposal_id] = proposal
        return proposal

    def review(
        self,
        proposal_id: str,
        *,
        approved: bool,
        reviewer: str,
        note: str = "",
    ) -> EvolutionProposal:
        if not isinstance(reviewer, str) or not reviewer.strip():
            raise ValueError("reviewer identity is required")
        if len(note) > self.policy.max_summary_length:
            raise ValueError("review note exceeds the configured limit")
        with self._lock:
            current = self._proposals.get(proposal_id)
            if current is None:
                raise KeyError(f"unknown evolution proposal: {proposal_id}")
            if current.status is not EvolutionStatus.PROPOSED:
                raise ValueError("only proposed changes can be reviewed")
            updated = EvolutionProposal(
                proposal_id=current.proposal_id,
                source=current.source,
                scope=current.scope,
                summary=current.summary,
                evidence=current.evidence,
                expected_benefit=current.expected_benefit,
                risk=current.risk,
                status=(
                    EvolutionStatus.APPROVED if approved else EvolutionStatus.REJECTED
                ),
                created_at=current.created_at,
                reviewed_by=reviewer,
                review_note=note,
            )
            self._proposals[proposal_id] = updated
            return updated

    def get(self, proposal_id: str) -> EvolutionProposal | None:
        with self._lock:
            return self._proposals.get(proposal_id)

    def list(
        self, *, status: EvolutionStatus | None = None
    ) -> list[EvolutionProposal]:
        with self._lock:
            proposals = tuple(self._proposals.values())
        if status is not None:
            proposals = tuple(item for item in proposals if item.status is status)
        return sorted(proposals, key=lambda item: item.created_at)

    def capacity(self) -> dict[str, int]:
        with self._lock:
            total = len(self._proposals)
        return {"used": total, "maximum": self.policy.max_proposals}
