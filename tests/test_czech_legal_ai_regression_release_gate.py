"""Offline tests for the Czech legal AI regression and release gate."""
import pytest

from worldcore.czech_legal_ai_benchmark import CzechLegalAIBenchmark
from worldcore.czech_legal_ai_regression_release_gate import (
    CzechLegalAIRegressionReleaseGate,
    CzechLegalAIRegressionReleaseGateError,
)


def make_report(version, accuracy=1.0, retrieval=1.0):
    cases = [{
        "case_id": "retrieval-1",
        "task_type": "provision_retrieval",
        "expected_provision_ids": ["P1"],
        "review_status": "reviewed",
        "reviewed_by": "fixture-reviewer",
        "source_ref": "fixture:law",
    }]
    predictions = [{"case_id": "retrieval-1", "provision_ids": ["P1"]}]
    report = CzechLegalAIBenchmark().evaluate(
        cases, predictions, system_id="fixture-system", system_version=version
    )
    if accuracy != 1.0 or retrieval != 1.0:
        report["overall_accuracy"] = accuracy
        report["by_task"]["provision_retrieval"]["accuracy"] = retrieval
        report.pop("report_hash")
        report["report_hash"] = CzechLegalAIBenchmark._canonical_hash(report)
    return report


def checks():
    return [
        {"check_id": "unit-tests", "status": "passed", "evidence_ref": "local:pytest"},
        {"check_id": "schema-validation", "status": "passed", "evidence_ref": "local:schema"},
    ]


def test_release_gate_approves_only_when_all_checks_pass():
    result = CzechLegalAIRegressionReleaseGate().evaluate(
        make_report("1.0"), make_report("1.1"),
        release_checks=checks(),
        required_check_ids=["unit-tests", "schema-validation"],
        minimum_task_accuracy={"provision_retrieval": 0.95},
    )
    assert result["decision"] == "approved_for_release_candidate"
    assert result["release_gate_passed"] is True
    assert result["deployment_executed"] is False


def test_overall_regression_blocks_release():
    result = CzechLegalAIRegressionReleaseGate().evaluate(
        make_report("1.0", accuracy=1.0),
        make_report("1.1", accuracy=0.90),
        release_checks=checks(), required_check_ids=["unit-tests"],
        maximum_overall_drop=0.02,
    )
    assert result["decision"] == "blocked"
    assert any(item["code"] == "OVERALL_ACCURACY_REGRESSION" for item in result["failures"])


def test_task_threshold_blocks_release():
    result = CzechLegalAIRegressionReleaseGate().evaluate(
        make_report("1.0"), make_report("1.1", retrieval=0.5),
        release_checks=checks(), required_check_ids=["unit-tests"],
        minimum_task_accuracy={"provision_retrieval": 0.9},
    )
    assert any(item["code"] == "TASK_ACCURACY_BELOW_THRESHOLD" for item in result["failures"])


def test_missing_required_check_blocks_release():
    result = CzechLegalAIRegressionReleaseGate().evaluate(
        make_report("1.0"), make_report("1.1"),
        release_checks=checks(), required_check_ids=["security-scan"],
    )
    assert any(item["code"] == "REQUIRED_CHECK_MISSING" for item in result["failures"])


def test_not_run_check_blocks_release():
    evidence = checks()
    evidence[0]["status"] = "not_run"
    result = CzechLegalAIRegressionReleaseGate().evaluate(
        make_report("1.0"), make_report("1.1"),
        release_checks=evidence, required_check_ids=["unit-tests"],
    )
    assert any(item["code"] == "REQUIRED_CHECK_NOT_PASSED" for item in result["failures"])


def test_missing_check_evidence_blocks_release():
    evidence = checks()
    evidence[0]["evidence_ref"] = ""
    result = CzechLegalAIRegressionReleaseGate().evaluate(
        make_report("1.0"), make_report("1.1"),
        release_checks=evidence, required_check_ids=["unit-tests"],
    )
    assert any(item["code"] == "REQUIRED_CHECK_EVIDENCE_MISSING" for item in result["failures"])


def test_changed_benchmark_definition_blocks_by_default():
    baseline = make_report("1.0")
    candidate = make_report("1.1")
    candidate["benchmark_definition_hash"] = "f" * 64
    candidate.pop("report_hash")
    candidate["report_hash"] = CzechLegalAIBenchmark._canonical_hash(candidate)
    result = CzechLegalAIRegressionReleaseGate().evaluate(
        baseline, candidate, release_checks=checks(), required_check_ids=[],
    )
    assert any(item["code"] == "BENCHMARK_DEFINITION_CHANGED" for item in result["failures"])


def test_invalid_benchmark_report_rejected():
    candidate = make_report("1.1")
    candidate["overall_accuracy"] = 0.2
    with pytest.raises(CzechLegalAIRegressionReleaseGateError):
        CzechLegalAIRegressionReleaseGate().evaluate(
            make_report("1.0"), candidate, release_checks=checks(), required_check_ids=[],
        )


def test_decision_hash_detects_tampering():
    result = CzechLegalAIRegressionReleaseGate().evaluate(
        make_report("1.0"), make_report("1.1"),
        release_checks=checks(), required_check_ids=["unit-tests"],
    )
    assert CzechLegalAIRegressionReleaseGate.verify_decision(result)
    result["decision"] = "blocked"
    assert not CzechLegalAIRegressionReleaseGate.verify_decision(result)


def test_duplicate_release_check_ids_rejected():
    evidence = checks()
    evidence.append(dict(evidence[0]))
    with pytest.raises(CzechLegalAIRegressionReleaseGateError):
        CzechLegalAIRegressionReleaseGate().evaluate(
            make_report("1.0"), make_report("1.1"),
            release_checks=evidence, required_check_ids=["unit-tests"],
        )
