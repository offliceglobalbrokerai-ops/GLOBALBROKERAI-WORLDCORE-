import pytest

from worldcore.ai.evolution_knowledge_engine import EvolutionKnowledgeEngine
from worldcore.ai.evolution_ledger import EvolutionLedger


def create(ledger, *, component="compute.scheduler", metric="throughput"):
    return ledger.create_experiment(
        owner_id="owner-a", component=component,
        hypothesis="Improve throughput while preserving correctness.",
        baseline_commit="base-sha", candidate_ref="candidate-sha",
        target_metric=metric, direction="higher", minimum_improvement_pct=5,
    )


def add_finalized_triplet(ledger, experiment, *, candidate=120, replication=121,
                          correctness=True, security=True):
    for role, run_id, commit, value in (
        ("baseline", "base-run", "base-sha", 100),
        ("candidate", "candidate-run", "candidate-sha", candidate),
        ("replication", "replication-run", "candidate-sha", replication),
    ):
        ledger.record_measurement(
            experiment.experiment_id, owner_id="owner-a", role=role,
            run_id=run_id, commit_ref=commit, metrics={"throughput": value},
            correctness_passed=correctness if role == "candidate" else True,
            security_passed=security if role == "candidate" else True,
            environment={"runtime": "test", "workload": "fixed"},
        )
    return ledger.evaluate(experiment.experiment_id, owner_id="owner-a")


def test_capture_is_persistent_and_idempotent(tmp_path):
    ledger = EvolutionLedger(tmp_path / "ledger.db")
    experiment = create(ledger)
    add_finalized_triplet(ledger, experiment)
    path = tmp_path / "knowledge.db"
    engine = EvolutionKnowledgeEngine(ledger, path)

    first = engine.capture(experiment.experiment_id, owner_id="owner-a")
    second = engine.capture(experiment.experiment_id, owner_id="owner-a")
    reopened = EvolutionKnowledgeEngine(ledger, path)

    assert first.record_id == second.record_id
    assert first.evidence_fingerprint == second.evidence_fingerprint
    assert reopened.get(first.record_id, owner_id="owner-a") == first
    assert first.evidence["schema_version"] == 1


def test_capture_rejects_experiment_before_final_decision(tmp_path):
    ledger = EvolutionLedger(tmp_path / "ledger.db")
    experiment = create(ledger)
    engine = EvolutionKnowledgeEngine(ledger, tmp_path / "knowledge.db")
    with pytest.raises(ValueError, match="finalized"):
        engine.capture(experiment.experiment_id, owner_id="owner-a")


def test_capture_rejects_missing_measurement_evidence(tmp_path):
    ledger = EvolutionLedger(tmp_path / "ledger.db")
    experiment = create(ledger)
    ledger.evaluate(experiment.experiment_id, owner_id="owner-a")
    engine = EvolutionKnowledgeEngine(ledger, tmp_path / "knowledge.db")
    with pytest.raises(ValueError, match="incomplete"):
        engine.capture(experiment.experiment_id, owner_id="owner-a")


def test_owner_scope_and_similar_lookup(tmp_path):
    ledger = EvolutionLedger(tmp_path / "ledger.db")
    experiment = create(ledger)
    add_finalized_triplet(ledger, experiment)
    engine = EvolutionKnowledgeEngine(ledger, tmp_path / "knowledge.db")
    record = engine.capture(experiment.experiment_id, owner_id="owner-a")

    assert engine.get(record.record_id, owner_id="owner-b") is None
    assert engine.list_recent(owner_id="owner-b") == ()
    matches = engine.find_similar(
        owner_id="owner-a", component="compute.scheduler",
        target_metric="throughput", direction="higher",
    )
    assert [item.record_id for item in matches] == [record.record_id]


def test_rejected_experiment_is_stored_as_rejected_evidence(tmp_path):
    ledger = EvolutionLedger(tmp_path / "ledger.db")
    experiment = create(ledger)
    add_finalized_triplet(ledger, experiment, candidate=101, replication=101,
                          correctness=False)
    engine = EvolutionKnowledgeEngine(ledger, tmp_path / "knowledge.db")
    record = engine.capture(experiment.experiment_id, owner_id="owner-a")
    assert record.experiment_status == "rejected"
    assert record.evidence["analysis"]["follow_up_hypotheses"] == []


def test_query_limits_are_bounded(tmp_path):
    ledger = EvolutionLedger(tmp_path / "ledger.db")
    engine = EvolutionKnowledgeEngine(ledger, tmp_path / "knowledge.db")
    with pytest.raises(ValueError, match="limit"):
        engine.list_recent(owner_id="owner-a", limit=101)
    with pytest.raises(ValueError, match="direction"):
        engine.find_similar(
            owner_id="owner-a", component="compute",
            target_metric="throughput", direction="unknown",
        )
