"""Tests for bounded hypothesis and test-plan discovery registry."""
import pytest

from worldcore.kernel.knowledge_discovery import (
    DiscoveryError, Hypothesis, KnowledgeDiscoveryRegistry, ResearchQuestion, TestPlan,
)


def prepared():
    registry = KnowledgeDiscoveryRegistry()
    registry.add_question(ResearchQuestion("q1", "Can scheduling reduce latency?", "scheduler"))
    registry.add_hypothesis(Hypothesis(
        "h1", "q1", "A priority-aware queue reduces tail latency",
        "Prioritize deadline-sensitive work under bounded load", ("internal-benchmark-42",),
    ))
    return registry


def test_hypothesis_requires_explicit_review_before_test_plan():
    registry = prepared()
    plan = TestPlan("p1", "h1", "Compare tail latency", ({"load": 10},))
    with pytest.raises(DiscoveryError, match="approved hypothesis"):
        registry.add_test_plan(plan)
    registry.review_hypothesis("h1", decision="approved", reviewer="reviewer-a", reason="Scope is testable")
    registry.add_test_plan(plan)
    snapshot = registry.snapshot()
    assert snapshot["test_plans"] == 1
    assert snapshot["decisions"]["h1"] == "approved"


def test_rejection_is_recorded_and_decision_is_immutable():
    registry = prepared()
    registry.review_hypothesis("h1", decision="rejected", reviewer="reviewer-b", reason="Insufficient evidence")
    with pytest.raises(DiscoveryError, match="immutable"):
        registry.review_hypothesis("h1", decision="approved", reviewer="reviewer-a", reason="Changed mind")
    assert registry.snapshot()["decisions"]["h1"] == "rejected"


def test_event_chain_is_linked_and_deterministic():
    first = prepared().snapshot()
    second = prepared().snapshot()
    assert first == second
    assert first["event_count"] == 2
    assert first["events"][1]["previous_sha256"] == first["events"][0]["event_sha256"]


def test_duplicate_ids_and_missing_provenance_are_rejected():
    registry = prepared()
    with pytest.raises(DiscoveryError, match="duplicate question"):
        registry.add_question(ResearchQuestion("q1", "Another question", "scope"))
    with pytest.raises(DiscoveryError, match="provenance"):
        registry.add_hypothesis(Hypothesis("h2", "q1", "Claim", "Reason", ()))


def test_bounds_and_invalid_cases_are_rejected():
    registry = KnowledgeDiscoveryRegistry(max_questions=1, max_cases_per_plan=1)
    registry.add_question(ResearchQuestion("q1", "Question", "scope"))
    with pytest.raises(DiscoveryError, match="question limit"):
        registry.add_question(ResearchQuestion("q2", "Question two", "scope"))
    registry.add_hypothesis(Hypothesis("h1", "q1", "Claim", "Reason", ("ref",)))
    registry.review_hypothesis("h1", decision="approved", reviewer="r", reason="ok")
    with pytest.raises(DiscoveryError, match="bounded"):
        registry.add_test_plan(TestPlan("p1", "h1", "objective", ({"x": 1}, {"x": 2})))
