import pytest

from worldcore.ai.evolution_experiment_generator import EvolutionExperimentGenerator
from worldcore.ai.evolution_knowledge_engine import EvolutionKnowledgeEngine
from worldcore.ai.evolution_ledger import EvolutionLedger


def make_record(tmp_path, *, correctness=True):
    ledger = EvolutionLedger(tmp_path / "ledger.db")
    exp = ledger.create_experiment(
        owner_id="owner-a", component="compute.scheduler",
        hypothesis="Improve throughput safely.", baseline_commit="base",
        candidate_ref="candidate", target_metric="throughput",
        direction="higher", minimum_improvement_pct=5,
    )
    for role, run, commit, value in (
        ("baseline", "b", "base", 100),
        ("candidate", "c", "candidate", 120),
        ("replication", "r", "candidate", 121),
    ):
        ledger.record_measurement(
            exp.experiment_id, owner_id="owner-a", role=role, run_id=run,
            commit_ref=commit, metrics={"throughput": value},
            correctness_passed=correctness if role == "candidate" else True,
            security_passed=True, environment={"runtime": "test", "workload": "fixed"},
        )
    ledger.evaluate(exp.experiment_id, owner_id="owner-a")
    engine = EvolutionKnowledgeEngine(ledger, tmp_path / "knowledge.db")
    return ledger, engine.capture(exp.experiment_id, owner_id="owner-a"), engine


def test_proposal_preserves_source_evidence(tmp_path):
    _, record, engine = make_record(tmp_path)
    proposals = EvolutionExperimentGenerator(engine).propose_from_record(
        record.record_id, owner_id="owner-a"
    )
    assert len(proposals) == 1
    assert proposals[0].source_record_id == record.record_id
    assert proposals[0].source_evidence_fingerprint == record.evidence_fingerprint
    assert proposals[0].requires_human_review


def test_rejected_experiment_never_generates_proposal(tmp_path):
    _, record, engine = make_record(tmp_path, correctness=False)
    assert record.experiment_status == "rejected"
    assert EvolutionExperimentGenerator(engine).propose_from_record(
        record.record_id, owner_id="owner-a"
    ) == ()


def test_owner_scope_is_enforced(tmp_path):
    _, record, engine = make_record(tmp_path)
    with pytest.raises(KeyError, match="not found"):
        EvolutionExperimentGenerator(engine).propose_from_record(
            record.record_id, owner_id="owner-b"
        )


def test_explicit_plan_creation_carries_provenance(tmp_path):
    from worldcore.ai.core_one import AICoreOne
    from worldcore.ai.evolution_coordinator import EvolutionCoordinator

    _, record, engine = make_record(tmp_path)
    proposal = EvolutionExperimentGenerator(engine).propose_from_record(
        record.record_id, owner_id="owner-a"
    )[0]
    core = AICoreOne(max_workers=2, max_pending=8)
    handlers = {name: (lambda payload: {"ok": True}) for name in (
        "hypothesis", "candidate_design", "independent_review",
        "security_review", "replication_plan",
    )}
    coordinator = EvolutionCoordinator(
        core, EvolutionLedger(tmp_path / "plan.db"), handlers=handlers
    )
    try:
        with pytest.raises(PermissionError, match="owner mismatch"):
            EvolutionExperimentGenerator(engine).create_plan(
                proposal, coordinator, owner_id="owner-b",
                baseline_commit="base", candidate_ref="next",
            )
        plan = EvolutionExperimentGenerator(engine).create_plan(
            proposal, coordinator, owner_id="owner-a",
            baseline_commit="base", candidate_ref="next",
        )
        source = plan.tasks[0].payload["context"]["evolution_provenance"]
        assert source["source_record_id"] == record.record_id
        assert source["source_evidence_fingerprint"] == record.evidence_fingerprint
    finally:
        core.shutdown()
