import pytest

from worldcore.ai.result_verifier import (
    AgentReview,
    AgentResultVerifier,
    VerificationError,
    canonical_result_digest,
)


def review(reviewer, digest, verdict="approve", evidence="checked assumptions and output"):
    return AgentReview(reviewer, digest, verdict, evidence)


def test_independent_quorum_verifies_canonical_result():
    result = {"answer": 42, "checks": ["schema", "bounds"]}
    digest = canonical_result_digest(result)
    report = AgentResultVerifier().verify(
        producer_id="agent-a",
        result=result,
        reviews=[review("agent-b", digest), review("agent-c", digest)],
    )
    assert report.verified
    assert report.status == "verified"
    assert report.review_count == 2
    assert report.approval_count == 2


def test_producer_cannot_self_approve():
    result = {"answer": 42}
    digest = canonical_result_digest(result)
    report = AgentResultVerifier().verify(
        producer_id="agent-a",
        result=result,
        reviews=[review("agent-a", digest), review("agent-b", digest)],
    )
    assert report.status == "insufficient_reviews"
    assert "producer_self_review_ignored" in report.reasons


def test_duplicate_reviewer_counts_only_once():
    result = {"answer": 42}
    digest = canonical_result_digest(result)
    report = AgentResultVerifier().verify(
        producer_id="agent-a",
        result=result,
        reviews=[
            review("agent-b", digest),
            review("agent-b", digest),
            review("agent-c", digest),
        ],
    )
    assert report.verified
    assert report.review_count == 2
    assert "duplicate_reviewer_ignored" in report.reasons


def test_stale_digest_cannot_approve_changed_result():
    result = {"answer": 43}
    old_digest = canonical_result_digest({"answer": 42})
    report = AgentResultVerifier().verify(
        producer_id="agent-a",
        result=result,
        reviews=[review("agent-b", old_digest), review("agent-c", old_digest)],
    )
    assert report.status == "insufficient_reviews"
    assert "stale_or_mismatched_digest_ignored" in report.reasons


def test_any_independent_rejection_blocks_verification():
    result = {"answer": 42}
    digest = canonical_result_digest(result)
    report = AgentResultVerifier().verify(
        producer_id="agent-a",
        result=result,
        reviews=[
            review("agent-b", digest),
            review("agent-c", digest, "reject", "reproduced a failing case"),
        ],
    )
    assert report.status == "rejected"
    assert not report.verified


def test_missing_or_invalid_evidence_does_not_count():
    result = {"answer": 42}
    digest = canonical_result_digest(result)
    report = AgentResultVerifier().verify(
        producer_id="agent-a",
        result=result,
        reviews=[
            review("agent-b", digest, evidence=""),
            review("agent-c", digest, verdict="maybe"),
        ],
    )
    assert report.status == "insufficient_reviews"


@pytest.mark.parametrize("value", [float("nan"), object(), {"x": float("inf")}])
def test_digest_rejects_non_json_or_non_finite_data(value):
    with pytest.raises(VerificationError):
        canonical_result_digest(value)


def test_invalid_quorum_is_rejected():
    with pytest.raises(VerificationError):
        AgentResultVerifier().verify(
            producer_id="agent-a", result={"ok": True}, reviews=[],
            required_reviewers=0,
        )
