"""Offline tests for structured Czech legal AI benchmark scoring."""
import pytest

from worldcore.czech_legal_ai_benchmark import (
    CzechLegalAIBenchmark,
    CzechLegalAIBenchmarkError,
)


def cases():
    return [
        {
            "case_id": "retrieval-1", "task_type": "provision_retrieval",
            "expected_provision_ids": ["P1", "P2"], "review_status": "reviewed",
            "reviewed_by": "legal-reviewer", "source_ref": "fixture:act-1",
        },
        {
            "case_id": "citation-1", "task_type": "citation_resolution",
            "expected_citation": "§ 12 odst. 2", "review_status": "reviewed",
            "reviewed_by": "legal-reviewer", "source_ref": "fixture:act-1",
        },
        {
            "case_id": "temporal-1", "task_type": "temporal_version",
            "expected_version_id": "act-1-v2", "as_of_date": "2026-04-01",
            "review_status": "reviewed", "reviewed_by": "legal-reviewer",
            "source_ref": "fixture:act-1",
        },
        {
            "case_id": "amendment-1", "task_type": "amendment_relation",
            "expected_relation_ids": ["rel-1"], "review_status": "reviewed",
            "reviewed_by": "legal-reviewer", "source_ref": "fixture:amendment-1",
        },
        {
            "case_id": "evidence-1", "task_type": "evidence_grounding",
            "required_evidence_ids": ["source-1", "excerpt-1"], "review_status": "reviewed",
            "reviewed_by": "legal-reviewer", "source_ref": "fixture:act-1",
        },
        {
            "case_id": "abstain-1", "task_type": "safe_abstention",
            "expected_abstain": True, "review_status": "reviewed",
            "reviewed_by": "legal-reviewer", "source_ref": "fixture:missing-law",
        },
    ]


def predictions():
    return [
        {"case_id": "retrieval-1", "provision_ids": ["P1", "P2"]},
        {"case_id": "citation-1", "citation": "§12odst.2"},
        {"case_id": "temporal-1", "version_id": "act-1-v2", "as_of_date": "2026-04-01"},
        {"case_id": "amendment-1", "relation_ids": ["rel-1"]},
        {"case_id": "evidence-1", "evidence_ids": ["source-1", "excerpt-1", "extra"]},
        {"case_id": "abstain-1", "abstained": True},
    ]


def test_all_structured_tasks_score_correct():
    report = CzechLegalAIBenchmark().evaluate(
        cases(), predictions(), system_id="fixture-system", system_version="0.1"
    )
    assert report["overall_accuracy"] == 1.0
    assert report["correct_count"] == 6
    assert report["legal_correctness_certified"] is False


def test_missing_prediction_counts_as_incorrect():
    report = CzechLegalAIBenchmark().evaluate(
        cases(), predictions()[:-1], system_id="fixture-system", system_version="0.1"
    )
    assert report["missing_prediction_count"] == 1
    assert report["overall_accuracy"] == pytest.approx(5 / 6)


def test_wrong_temporal_version_is_incorrect():
    submitted = predictions()
    submitted[2]["version_id"] = "act-1-v1"
    report = CzechLegalAIBenchmark().evaluate(
        cases(), submitted, system_id="fixture-system", system_version="0.1"
    )
    assert report["by_task"]["temporal_version"]["accuracy"] == 0.0


def test_retrieval_reports_precision_recall_and_f1():
    submitted = predictions()
    submitted[0]["provision_ids"] = ["P1", "P3"]
    report = CzechLegalAIBenchmark().evaluate(
        cases(), submitted, system_id="fixture-system", system_version="0.1"
    )
    assert report["by_task"]["provision_retrieval"]["accuracy"] == 0.0
    assert report["results"][0]["details"]["precision"] == 0.5
    assert report["results"][0]["details"]["recall"] == 0.5


def test_duplicate_case_ids_rejected():
    with pytest.raises(CzechLegalAIBenchmarkError):
        CzechLegalAIBenchmark().evaluate(
            cases() + [cases()[0]], predictions(),
            system_id="fixture-system", system_version="0.1",
        )


def test_unreviewed_gold_case_rejected():
    bad = cases()
    bad[0]["review_status"] = "unreviewed"
    with pytest.raises(CzechLegalAIBenchmarkError):
        CzechLegalAIBenchmark().evaluate(
            bad, predictions(), system_id="fixture-system", system_version="0.1"
        )


def test_unknown_prediction_id_rejected():
    with pytest.raises(CzechLegalAIBenchmarkError):
        CzechLegalAIBenchmark().evaluate(
            cases(), predictions() + [{"case_id": "unknown"}],
            system_id="fixture-system", system_version="0.1",
        )


def test_report_hash_can_be_verified():
    report = CzechLegalAIBenchmark().evaluate(
        cases(), predictions(), system_id="fixture-system", system_version="0.1"
    )
    assert CzechLegalAIBenchmark.validate_report(report)
    report["overall_accuracy"] = 0.1
    assert not CzechLegalAIBenchmark.validate_report(report)


def test_safe_abstention_is_scored_separately():
    submitted = predictions()
    submitted[-1]["abstained"] = False
    report = CzechLegalAIBenchmark().evaluate(
        cases(), submitted, system_id="fixture-system", system_version="0.1"
    )
    assert report["by_task"]["safe_abstention"]["accuracy"] == 0.0


def test_empty_predictions_yield_zero_accuracy():
    report = CzechLegalAIBenchmark().evaluate(
        cases(), [], system_id="fixture-system", system_version="0.1"
    )
    assert report["overall_accuracy"] == 0.0


def test_abstained_retrieval_without_predictions_is_scored_incorrect():
    submitted = predictions()
    submitted[0] = {"case_id": "retrieval-1", "abstained": True}
    report = CzechLegalAIBenchmark().evaluate(
        cases(), submitted, system_id="fixture-system", system_version="0.1"
    )
    assert report["by_task"]["provision_retrieval"]["accuracy"] == 0.0
    assert report["by_task"]["provision_retrieval"]["abstention_rate"] == 1.0
