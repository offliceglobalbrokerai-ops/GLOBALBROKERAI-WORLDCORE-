import sqlite3

import pytest

from worldcore.ai.evolution_ledger import EvolutionLedger


def make_experiment(ledger, *, direction="higher", minimum=5.0):
    return ledger.create_experiment(
        owner_id="developer-1",
        component="compute.scheduler",
        hypothesis="The candidate improves measured throughput without weakening gates.",
        baseline_commit="baseline-sha",
        candidate_ref="candidate-sha",
        target_metric="throughput_ops_s",
        direction=direction,
        minimum_improvement_pct=minimum,
    )


def record_triplet(ledger, experiment, *, base, candidate, replication,
                   correctness=True, security=True, environment=None):
    env = environment or {"python": "3.11", "cpu": "test-cpu", "workload": "fixed-v1"}
    for role, run_id, commit, value, correct, secure in (
        ("baseline", "run-baseline", "baseline-sha", base, True, True),
        ("candidate", "run-candidate", "candidate-sha", candidate, correctness, security),
        ("replication", "run-replication", "candidate-sha", replication, True, True),
    ):
        ledger.record_measurement(
            experiment.experiment_id,
            owner_id="developer-1",
            role=role,
            run_id=run_id,
            commit_ref=commit,
            metrics={"throughput_ops_s": value, "latency_ms": 10},
            correctness_passed=correct,
            security_passed=secure,
            environment=env,
        )


def test_reproducible_improvement_is_verified_only_for_human_review(tmp_path):
    ledger = EvolutionLedger(tmp_path / "evolution.db")
    experiment = make_experiment(ledger)
    record_triplet(ledger, experiment, base=100, candidate=120, replication=122)

    result = ledger.evaluate(experiment.experiment_id, owner_id="developer-1")

    assert result.status == "verified_for_human_review"
    assert result.decision["accepted_for_human_review"] is True
    assert result.decision["improvement_pct"] == 20
    assert result.decision["automatic_merge"] is False
    assert result.decision["automatic_deployment"] is False


def test_candidate_fails_closed_when_correctness_gate_fails(tmp_path):
    ledger = EvolutionLedger(tmp_path / "evolution.db")
    experiment = make_experiment(ledger)
    record_triplet(
        ledger, experiment, base=100, candidate=120, replication=120,
        correctness=False,
    )

    result = ledger.evaluate(experiment.experiment_id, owner_id="developer-1")

    assert result.status == "rejected"
    assert "candidate_correctness_failed" in result.decision["reasons"]


def test_candidate_fails_closed_when_security_gate_fails(tmp_path):
    ledger = EvolutionLedger(tmp_path / "evolution.db")
    experiment = make_experiment(ledger)
    record_triplet(
        ledger, experiment, base=100, candidate=120, replication=120,
        security=False,
    )

    result = ledger.evaluate(experiment.experiment_id, owner_id="developer-1")

    assert result.status == "rejected"
    assert "candidate_security_failed" in result.decision["reasons"]


def test_independent_replication_must_agree_with_candidate(tmp_path):
    ledger = EvolutionLedger(tmp_path / "evolution.db")
    experiment = make_experiment(ledger)
    record_triplet(ledger, experiment, base=100, candidate=120, replication=150)

    result = ledger.evaluate(experiment.experiment_id, owner_id="developer-1")

    assert result.status == "rejected"
    assert "independent_replication_mismatch" in result.decision["reasons"]


def test_environment_must_be_identical_across_runs(tmp_path):
    ledger = EvolutionLedger(tmp_path / "evolution.db")
    experiment = make_experiment(ledger)
    for role, run_id, commit, value, cpu in (
        ("baseline", "base", "baseline-sha", 100, "cpu-a"),
        ("candidate", "candidate", "candidate-sha", 120, "cpu-b"),
        ("replication", "replicate", "candidate-sha", 120, "cpu-a"),
    ):
        ledger.record_measurement(
            experiment.experiment_id, owner_id="developer-1", role=role, run_id=run_id, commit_ref=commit,
            metrics={"throughput_ops_s": value}, correctness_passed=True,
            security_passed=True, environment={"python": "3.11", "cpu": cpu},
        )
    result = ledger.evaluate(experiment.experiment_id, owner_id="developer-1")
    assert result.status == "rejected"
    assert "environment_mismatch" in result.decision["reasons"]


def test_lower_is_better_metric_uses_inverse_improvement(tmp_path):
    ledger = EvolutionLedger(tmp_path / "evolution.db")
    experiment = ledger.create_experiment(
        owner_id="developer-1", component="storage", hypothesis="Reduce latency.",
        baseline_commit="baseline-sha", candidate_ref="candidate-sha",
        target_metric="latency_ms", direction="lower", minimum_improvement_pct=10,
    )
    env = {"python": "3.11", "workload": "fixed-v1"}
    for role, run_id, commit, value in (
        ("baseline", "base", "baseline-sha", 100),
        ("candidate", "candidate", "candidate-sha", 80),
        ("replication", "replicate", "candidate-sha", 82),
    ):
        ledger.record_measurement(
            experiment.experiment_id, owner_id="developer-1", role=role, run_id=run_id, commit_ref=commit,
            metrics={"latency_ms": value}, correctness_passed=True,
            security_passed=True, environment=env,
        )

    result = ledger.evaluate(experiment.experiment_id, owner_id="developer-1")

    assert result.status == "verified_for_human_review"
    assert result.decision["improvement_pct"] == 20


def test_missing_measurements_are_not_treated_as_success(tmp_path):
    ledger = EvolutionLedger(tmp_path / "evolution.db")
    experiment = make_experiment(ledger)
    result = ledger.evaluate(experiment.experiment_id, owner_id="developer-1")
    assert result.status == "rejected"
    assert any(reason.startswith("missing_measurements:") for reason in result.decision["reasons"])


def test_measurements_are_immutable_after_decision(tmp_path):
    ledger = EvolutionLedger(tmp_path / "evolution.db")
    experiment = make_experiment(ledger)
    ledger.evaluate(experiment.experiment_id, owner_id="developer-1")
    with pytest.raises(ValueError, match="immutable"):
        ledger.record_measurement(
            experiment.experiment_id, owner_id="developer-1", role="baseline", run_id="late",
            commit_ref="baseline-sha", metrics={"throughput_ops_s": 1},
            correctness_passed=True, security_passed=True,
            environment={"workload": "fixed"},
        )


def test_owner_scope_prevents_cross_user_reads_and_decisions(tmp_path):
    ledger = EvolutionLedger(tmp_path / "evolution.db")
    experiment = make_experiment(ledger)
    assert ledger.get_experiment(experiment.experiment_id, owner_id="other-user") is None
    with pytest.raises(KeyError):
        ledger.evaluate(experiment.experiment_id, owner_id="other-user")


def test_owner_scope_prevents_cross_user_measurement_writes(tmp_path):
    ledger = EvolutionLedger(tmp_path / "evolution.db")
    experiment = make_experiment(ledger)
    with pytest.raises(KeyError):
        ledger.record_measurement(
            experiment.experiment_id, owner_id="other-user", role="baseline",
            run_id="foreign-run", commit_ref="baseline-sha",
            metrics={"throughput_ops_s": 100}, correctness_passed=True,
            security_passed=True, environment={"workload": "fixed"},
        )


@pytest.mark.parametrize("bad", [True, -1, float("nan"), float("inf")])
def test_invalid_metric_values_are_rejected(tmp_path, bad):
    ledger = EvolutionLedger(tmp_path / "evolution.db")
    experiment = make_experiment(ledger)
    with pytest.raises(ValueError):
        ledger.record_measurement(
            experiment.experiment_id, owner_id="developer-1", role="baseline", run_id="invalid-run",
            commit_ref="baseline-sha", metrics={"throughput_ops_s": bad},
            correctness_passed=True, security_passed=True,
            environment={"workload": "fixed"},
        )


def test_duplicate_measurement_role_and_run_id_are_rejected(tmp_path):
    ledger = EvolutionLedger(tmp_path / "evolution.db")
    experiment = make_experiment(ledger)
    kwargs = dict(
        commit_ref="baseline-sha", metrics={"throughput_ops_s": 100},
        correctness_passed=True, security_passed=True,
        environment={"workload": "fixed"},
    )
    ledger.record_measurement(
        experiment.experiment_id, owner_id="developer-1", role="baseline", run_id="unique-run", **kwargs
    )
    with pytest.raises(sqlite3.IntegrityError):
        ledger.record_measurement(
            experiment.experiment_id, owner_id="developer-1", role="baseline", run_id="second-run", **kwargs
        )
    with pytest.raises(sqlite3.IntegrityError):
        ledger.record_measurement(
            experiment.experiment_id, owner_id="developer-1", role="candidate", run_id="unique-run", **kwargs
        )


def test_database_connections_are_closed_after_operations(tmp_path):
    journal = EvolutionLedger(tmp_path / "connection-lifecycle.db")
    connection = journal._connect()
    connection.close()
    with journal._managed_connection() as managed:
        managed.execute("SELECT 1")
        saved = managed
    with pytest.raises(sqlite3.ProgrammingError, match="closed"):
        saved.execute("SELECT 1")
