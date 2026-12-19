"""Tests for bounded repeated experimental intelligence runs."""
import pytest

from worldcore.kernel.experimental_intelligence import (
    ExperimentCase, ExperimentalIntelligenceEngine, ExperimentalIntelligenceError,
)


def prepared():
    engine = ExperimentalIntelligenceEngine(max_cases=4, max_trials=3)
    engine.register("good", lambda data: data["x"])
    engine.register("bad", lambda data: None)
    cases = (
        ExperimentCase("normal", {"x": 2}, 2),
        ExperimentCase("edge", {"x": 0}, 0, ("boundary",)),
        ExperimentCase("hostile", {"x": -1}, -1, ("adversarial",)),
    )
    return engine, cases


def test_repeated_trials_rank_candidates_and_capture_evidence():
    engine, cases = prepared()
    report = engine.run(experiment_id="exp1", hypothesis_id="hyp1", plan_id="plan1",
                        provenance=("review-record-1",), cases=cases, trials=2)
    assert report["ranking"][0]["candidate_id"] == "good"
    assert report["ranking"][0]["mean_score"] == 1.0
    assert report["ranking"][0]["stable"] is True
    assert report["ranking"][1]["mean_score"] == 0.0
    assert report["trial_count"] == 4
    assert report["tag_counts"] == {"adversarial": 1, "boundary": 1, "standard": 1}
    assert report["events"][1]["previous_sha256"] == report["events"][0]["event_sha256"]
    assert len(report["report_sha256"]) == 64


def test_invalid_bounds_and_duplicate_cases_are_rejected():
    engine, cases = prepared()
    with pytest.raises(ExperimentalIntelligenceError, match="trials"):
        engine.run(experiment_id="e", hypothesis_id="h", plan_id="p",
                   provenance=("ref",), cases=cases, trials=4)
    with pytest.raises(ExperimentalIntelligenceError, match="duplicate"):
        engine.run(experiment_id="e", hypothesis_id="h", plan_id="p",
                   provenance=("ref",), cases=(cases[0], cases[0]))


def test_non_json_outputs_fail_closed_as_failed_trial():
    engine = ExperimentalIntelligenceEngine()
    engine.register("bad-output", lambda data: object())
    report = engine.run(experiment_id="e", hypothesis_id="h", plan_id="p",
                        provenance=("ref",), cases=(ExperimentCase("c", {}, None),))
    assert report["ranking"][0]["passed"] == 0
    assert report["trials"][0]["case_results"][0]["error_type"] == "ExperimentalIntelligenceError"


def test_invalid_tags_and_missing_provenance_are_rejected():
    engine = ExperimentalIntelligenceEngine()
    engine.register("candidate", lambda data: 1)
    with pytest.raises(ExperimentalIntelligenceError, match="provenance"):
        engine.run(experiment_id="e", hypothesis_id="h", plan_id="p",
                   provenance=(), cases=(ExperimentCase("c", {}, 1),))
    with pytest.raises(ExperimentalIntelligenceError, match="tags"):
        engine.run(experiment_id="e", hypothesis_id="h", plan_id="p",
                   provenance=("ref",), cases=(ExperimentCase("c", {}, 1, ("unknown",)),))
