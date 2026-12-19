"""Tests for the deterministic bounded algorithm experiment lab."""
import hashlib
import json

import pytest

from worldcore.kernel.algorithm_lab import AlgorithmLab, AlgorithmLabError, EvaluationCase


def cases():
    return (
        EvaluationCase("small", {"x": 1}, 2),
        EvaluationCase("large", {"x": 4}, 5),
    )


def test_deterministic_ranking_and_report_digest():
    lab = AlgorithmLab()
    lab.register("perfect", lambda value: value["x"] + 1)
    lab.register("partial", lambda value: 2)
    report = lab.run(experiment_id="exp-1", cases=cases())
    assert [item["candidate_id"] for item in report["ranking"]] == ["perfect", "partial"]
    assert report["ranking"][0]["score"] == 1.0
    body = dict(report)
    digest = body.pop("report_sha256")
    canonical = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    assert hashlib.sha256(canonical.encode()).hexdigest() == digest


def test_ties_are_broken_by_candidate_id():
    lab = AlgorithmLab()
    lab.register("zeta", lambda value: value["x"] + 1)
    lab.register("alpha", lambda value: value["x"] + 1)
    report = lab.run(experiment_id="exp", cases=cases())
    assert [item["candidate_id"] for item in report["ranking"]] == ["alpha", "zeta"]


def test_candidate_exception_is_recorded_without_aborting_other_candidates():
    lab = AlgorithmLab()
    lab.register("broken", lambda value: 1 / 0)
    lab.register("working", lambda value: value["x"] + 1)
    report = lab.run(experiment_id="exp", cases=cases())
    assert report["ranking"][0]["candidate_id"] == "working"
    assert report["ranking"][1]["case_results"][0]["error_type"] == "ZeroDivisionError"


def test_invalid_candidate_output_is_not_json_safe():
    lab = AlgorithmLab()
    lab.register("bad", lambda value: object())
    report = lab.run(experiment_id="exp", cases=cases())
    assert report["ranking"][0]["passed"] == 0
    assert report["ranking"][0]["case_results"][0]["error_type"] == "AlgorithmLabError"


def test_duplicate_candidates_and_cases_are_rejected():
    lab = AlgorithmLab()
    lab.register("one", lambda value: value)
    with pytest.raises(AlgorithmLabError, match="already registered"):
        lab.register("one", lambda value: value)
    with pytest.raises(AlgorithmLabError, match="duplicate case_id"):
        lab.run(experiment_id="exp", cases=(
            EvaluationCase("same", {}, None), EvaluationCase("same", {}, None),
        ))


def test_candidate_and_case_limits_are_enforced():
    lab = AlgorithmLab(max_candidates=1, max_cases=1)
    lab.register("one", lambda value: value)
    with pytest.raises(AlgorithmLabError, match="candidate limit"):
        lab.register("two", lambda value: value)
    with pytest.raises(AlgorithmLabError, match="case limit"):
        lab.run(experiment_id="exp", cases=cases())


def test_empty_or_invalid_experiment_is_rejected():
    lab = AlgorithmLab()
    with pytest.raises(AlgorithmLabError, match="no registered candidates"):
        lab.run(experiment_id="exp", cases=cases())
    lab.register("one", lambda value: value)
    with pytest.raises(AlgorithmLabError, match="canonical identifier"):
        lab.run(experiment_id="../exp", cases=cases())
