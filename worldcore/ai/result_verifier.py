"""Independent, evidence-bound verification for parallel AI agent outputs.

A result is not trusted because its producing agent says it is correct.
Independent reviewers vote on a canonical digest; self-review, duplicate votes,
stale-digest votes, malformed evidence and insufficient quorum never verify it.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from typing import Any, Mapping, Sequence


class VerificationError(ValueError):
    """Invalid result or review evidence."""


@dataclass(frozen=True)
class AgentReview:
    reviewer_id: str
    result_digest: str
    verdict: str
    evidence: str


@dataclass(frozen=True)
class VerificationReport:
    status: str
    result_digest: str
    review_count: int
    approval_count: int
    rejection_count: int
    required_reviewers: int
    independent_reviewers: tuple[str, ...]
    reasons: tuple[str, ...]

    @property
    def verified(self) -> bool:
        return self.status == "verified"


def canonical_result_digest(result: Any) -> str:
    """Return a stable SHA-256 digest for finite JSON-compatible result data."""
    try:
        encoded = json.dumps(
            result,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError, UnicodeError) as exc:
        raise VerificationError("result must be finite JSON-compatible data") from exc
    if len(encoded) > 1_000_000:
        raise VerificationError("result exceeds the 1 MB verification limit")
    return hashlib.sha256(encoded).hexdigest()


class AgentResultVerifier:
    """Apply independent-review quorum without allowing the producer to self-approve.

    Rejection is fail-closed: any valid independent rejection blocks verification.
    Reviewers must identify the exact digest they inspected, preventing stale
    approvals from being reused after the result changes.
    """

    def verify(
        self,
        *,
        producer_id: str,
        result: Any,
        reviews: Sequence[AgentReview],
        required_reviewers: int = 2,
    ) -> VerificationReport:
        if not isinstance(producer_id, str) or not producer_id.strip():
            raise VerificationError("producer_id must be a non-empty string")
        if (
            isinstance(required_reviewers, bool)
            or not isinstance(required_reviewers, int)
            or not 1 <= required_reviewers <= 32
        ):
            raise VerificationError("required_reviewers must be between 1 and 32")
        if not isinstance(reviews, Sequence) or isinstance(reviews, (str, bytes)):
            raise VerificationError("reviews must be a sequence of AgentReview values")
        if len(reviews) > 128:
            raise VerificationError("at most 128 reviews may be evaluated")

        digest = canonical_result_digest(result)
        seen: set[str] = set()
        independent: list[str] = []
        approvals = 0
        rejections = 0
        reasons: list[str] = []

        for review in reviews:
            if not isinstance(review, AgentReview):
                raise VerificationError("every review must be an AgentReview")
            reviewer = review.reviewer_id
            if not isinstance(reviewer, str) or not reviewer.strip():
                raise VerificationError("reviewer_id must be a non-empty string")
            if reviewer == producer_id:
                reasons.append("producer_self_review_ignored")
                continue
            if reviewer in seen:
                reasons.append("duplicate_reviewer_ignored")
                continue
            seen.add(reviewer)
            if review.result_digest != digest:
                reasons.append("stale_or_mismatched_digest_ignored")
                continue
            if not isinstance(review.verdict, str) or review.verdict not in {"approve", "reject"}:
                reasons.append("invalid_verdict_ignored")
                continue
            if not isinstance(review.evidence, str) or not review.evidence.strip():
                reasons.append("missing_evidence_ignored")
                continue
            if len(review.evidence) > 4000:
                reasons.append("oversized_evidence_ignored")
                continue

            independent.append(reviewer)
            if review.verdict == "approve":
                approvals += 1
            else:
                rejections += 1

        if rejections:
            status = "rejected"
            reasons.append("independent_rejection_blocks_result")
        elif len(independent) < required_reviewers:
            status = "insufficient_reviews"
            reasons.append("independent_review_quorum_not_met")
        elif approvals < required_reviewers:
            status = "insufficient_reviews"
            reasons.append("approval_quorum_not_met")
        else:
            status = "verified"
            reasons.append("independent_approval_quorum_met")

        return VerificationReport(
            status=status,
            result_digest=digest,
            review_count=len(independent),
            approval_count=approvals,
            rejection_count=rejections,
            required_reviewers=required_reviewers,
            independent_reviewers=tuple(sorted(independent)),
            reasons=tuple(reasons),
        )
