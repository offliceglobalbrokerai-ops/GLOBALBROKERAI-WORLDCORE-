"""Independent approval quorum contracts for critical changes."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class ApprovalDecision(StrEnum):
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    PENDING = "PENDING"


@dataclass(frozen=True, slots=True)
class ApprovalAuthority:
    authority_id: str
    domain: str
    key_fingerprint: str


class ApprovalQuorum:
    """Requires two distinct trust domains; a disagreement never auto-allows."""

    def evaluate(self, approvals: tuple[tuple[ApprovalAuthority, bool], ...]) -> ApprovalDecision:
        positive = {a.domain for a, yes in approvals if yes}
        negative = {a.domain for a, yes in approvals if not yes}
        if positive & negative:
            return ApprovalDecision.REJECTED
        if len(positive) >= 2:
            return ApprovalDecision.APPROVED
        if len(negative) >= 1:
            return ApprovalDecision.REJECTED
        return ApprovalDecision.PENDING
