import pytest

from worldcore.ai.evolution_intelligence_analyzer import EvolutionIntelligenceAnalyzer
from worldcore.ai.evolution_ledger import EvolutionLedger


def create(ledger):
    return ledger.create_experiment(
        owner_id="owner-a",
        component="compute.scheduler",
        hypothesis="Improve throughput without weakening correctness.",
        baseline_commit="base-sha",
        candidate_ref="candidate-sha",
        target_metric="throughput",
        direction="higher",
        minimum_improvement_pct=5,
    )


def add_triplet(ledger, experiment, *, candidate=120, replication=121,
                correctness=True, security=True, env_override=None):
    environment = {"runtime": "python-test", "workload": "fixed-v1"}
    for role, run_id, commit, value in (
        ("baseline", "base-run", "base-sha", 100),
        ("candidate", "candidate-run", "candidate-sha", candidate),
        ("replication", "replication-run", "candidate-sha", replication),
    ):
        ledger.record_measurement(
            experiment.experiment_id,
            owner_id="owner-a",
            role=role,
            run_id=run_id,
            commit_ref=commit,
            metrics={"throughput": value, "latency_ms": 10 if role == "baseline" else 12},
            correctness_passed=correctness if role == "candidate" else True,
            security_passed=security if role == "candidate" else True,
            environment=env_override if role == "replication" and env_override else environment,
        )


def test_analyzer_reports_comparisons_and_cautious_follow_up(tmp_path):
    ledger = EvolutionLedger(tmp_path / "ledger.db")
    experiment = create(ledger)
    add_triplet(ledger, experiment)
    ledger.evaluate(experiment.experiment_id, owner_id="owner-a")

    report = EvolutionIntelligenceAnalyzer(ledger).analyze(
        experiment.experiment_id, owner_id="owner-a"
    )
    target = next(item for item in report.comparisons if item.name == "throughput")
    assert report.evidence_complete is True
    assert target.change_pct == 20
    assert target.direction == "higher_is_better"
    assert report.status == "verified_for_human_review"
    assert len(report.follow_up_hypotheses) == 1
    assert report.follow_up_hypotheses[0].requires_human_review is True


def test_analyzer_returns_incomplete_report_without_inventing_metrics(tmp_path):
    ledger = EvolutionLedger(tmp_path / "ledger.db")
    experiment = create(ledger)
    report = EvolutionIntelligenceAnalyzer(ledger).analyze(
        experiment.experiment_id, owner_id="owner-a"
    )
    assert report.evidence_complete is False
    assert report.comparisons == ()
    assert report.insights[0].code == "evidence_incomplete"


def test_analyzer_surfaces_failed_gates_and_environment_mismatch(tmp_path):
    ledger = EvolutionLedger(tmp_path / "ledger.db")
    experiment = create(ledger)
    add_triplet(
        ledger, experiment, correctness=False,
        env_override={"runtime": "different", "workload": "fixed-v1"},
    )
    report = EvolutionIntelligenceAnalyzer(ledger).analyze(
        experiment.experiment_id, owner_id="owner-a"
    )
    codes = {item.code for item in report.insights}
    assert "candidate_correctness_failed" in codes
    assert "environment_mismatch" in codes
    assert report.follow_up_hypotheses == ()


def test_analyzer_does_not_guess_direction_of_secondary_metrics(tmp_path):
    ledger = EvolutionLedger(tmp_path / "ledger.db")
    experiment = create(ledger)
    add_triplet(ledger, experiment)
    report = EvolutionIntelligenceAnalyzer(ledger).analyze(
        experiment.experiment_id, owner_id="owner-a"
    )
    latency = next(item for item in report.comparisons if item.name == "latency_ms")
    assert latency.direction == "unclassified"
    assert not any(item.code == "secondary_metric_regression" for item in report.insights)


def test_analyzer_is_owner_scoped(tmp_path):
    ledger = EvolutionLedger(tmp_path / "ledger.db")
    experiment = create(ledger)
    with pytest.raises(KeyError, match="not found"):
        EvolutionIntelligenceAnalyzer(ledger).analyze(
            experiment.experiment_id, owner_id="owner-b"
        )


def test_zero_baseline_is_reported_without_division_by_zero(tmp_path):
    ledger = EvolutionLedger(tmp_path / "ledger.db")
    experiment = create(ledger)
    for role, run_id, commit, value in (
        ("baseline", "base-run", "base-sha", 0),
        ("candidate", "candidate-run", "candidate-sha", 5),
        ("replication", "replication-run", "candidate-sha", 5),
    ):
        ledger.record_measurement(
            experiment.experiment_id, owner_id="owner-a", role=role,
            run_id=run_id, commit_ref=commit,
            metrics={"throughput": value},
            correctness_passed=True, security_passed=True,
            environment={"workload": "zero-base"},
        )
    report = EvolutionIntelligenceAnalyzer(ledger).analyze(
        experiment.experiment_id, owner_id="owner-a"
    )
    assert any(item.code == "zero_baseline_nonzero_candidate" for item in report.insights)
    assert report.follow_up_hypotheses


def test_rejected_replication_does_not_generate_positive_follow_up(tmp_path):
    ledger = EvolutionLedger(tmp_path / "ledger.db")
    experiment = create(ledger)
    add_triplet(ledger, experiment, candidate=120, replication=150)
    result = ledger.evaluate(experiment.experiment_id, owner_id="owner-a")
    assert result.status == "rejected"

    report = EvolutionIntelligenceAnalyzer(ledger).analyze(
        experiment.experiment_id, owner_id="owner-a"
    )
    assert any(item.code == "replication_divergence" for item in report.insights)
    assert report.follow_up_hypotheses == ()
