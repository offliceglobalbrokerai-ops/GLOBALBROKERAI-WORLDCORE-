import pytest

from worldcore.ai.core_one import AICoreOne
from worldcore.ai.evolution_coordinator import (
    ROLE_DESCRIPTIONS,
    EvolutionCoordinator,
)
from worldcore.ai.evolution_ledger import EvolutionLedger
from worldcore.ai.result_verifier import AgentReview, canonical_result_digest


def make_coordinator(tmp_path, *, max_workers=2):
    core = AICoreOne(max_workers=3, max_pending=12)
    ledger = EvolutionLedger(tmp_path / "coordinator.db")
    handlers = {
        role: (lambda payload: {
            "role": payload["role"],
            "run_id": payload["run_id"],
            "safe": not payload["execute_generated_code"],
        })
        for role in ROLE_DESCRIPTIONS
    }
    coordinator = EvolutionCoordinator(
        core, ledger, handlers=handlers, max_workers=max_workers, max_pending=10
    )
    return core, ledger, coordinator


def test_plan_contains_five_unique_structured_roles_and_records_experiment(tmp_path):
    core, ledger, coordinator = make_coordinator(tmp_path)
    try:
        plan = coordinator.create_plan(
            owner_id="owner-a",
            component="compute.scheduler",
            hypothesis="Reduce scheduling overhead without changing output.",
            baseline_commit="base-sha",
            candidate_ref="candidate-sha",
            target_metric="operations_per_second",
            context={"workload": "fixed-v1"},
        )
        assert len(plan.tasks) == 5
        assert {task.role for task in plan.tasks} == set(ROLE_DESCRIPTIONS)
        assert len({task.run_id for task in plan.tasks}) == 5
        assert len({task.task_id for task in plan.tasks}) == 5
        assert plan.experiment.experiment_id == ledger.get_experiment(
            plan.experiment.experiment_id, owner_id="owner-a"
        ).experiment_id
        for task in plan.tasks:
            payload = task.payload
            assert payload["execute_generated_code"] is False
            assert payload["modify_source_control"] is False
            assert payload["context"] == {"workload": "fixed-v1"}
    finally:
        core.shutdown()


def test_schedule_uses_core_one_and_returns_trusted_role_results(tmp_path):
    core, _, coordinator = make_coordinator(tmp_path)
    try:
        plan = coordinator.create_plan(
            owner_id="owner-a", component="storage",
            hypothesis="Reduce allocation overhead.",
            baseline_commit="base", candidate_ref="candidate",
            target_metric="operations_per_second",
        )
        scheduled = coordinator.schedule(plan, owner_id="owner-a")
        assert len(scheduled) == 5
        results = [item.future.result(timeout=3) for item in scheduled]
        assert {item["role"] for item in results} == set(ROLE_DESCRIPTIONS)
        assert all(item["safe"] for item in results)
        assert all(item.receipt.node_id == coordinator.node.node_id for item in scheduled)
        persisted = coordinator.task_status(plan.plan_id, owner_id="owner-a")
        assert len(persisted) == 5
        assert all(item.status == "completed" for item in persisted)
        assert all(item.result["safe"] is True for item in persisted)
    finally:
        core.shutdown()


def test_plan_cannot_be_scheduled_by_another_owner_or_twice(tmp_path):
    core, _, coordinator = make_coordinator(tmp_path)
    try:
        plan = coordinator.create_plan(
            owner_id="owner-a", component="storage",
            hypothesis="Reduce allocation overhead.",
            baseline_commit="base", candidate_ref="candidate",
            target_metric="operations_per_second",
        )
        with pytest.raises(PermissionError, match="owner mismatch"):
            coordinator.schedule(plan, owner_id="owner-b")
        coordinator.schedule(plan, owner_id="owner-a")
        with pytest.raises(ValueError, match="already been scheduled"):
            coordinator.schedule(plan, owner_id="owner-a")
    finally:
        core.shutdown()


def test_context_must_be_bounded_finite_json(tmp_path):
    core, _, coordinator = make_coordinator(tmp_path)
    try:
        kwargs = dict(
            owner_id="owner-a", component="storage",
            hypothesis="Reduce allocation overhead.",
            baseline_commit="base", candidate_ref="candidate",
            target_metric="operations_per_second",
        )
        with pytest.raises(ValueError, match="finite JSON"):
            coordinator.create_plan(**kwargs, context={"bad": float("nan")})
        with pytest.raises(ValueError, match="64"):
            coordinator.create_plan(**kwargs, context={str(i): i for i in range(65)})
    finally:
        core.shutdown()


def test_handlers_must_match_declared_roles_exactly(tmp_path):
    core = AICoreOne(max_workers=2, max_pending=4)
    ledger = EvolutionLedger(tmp_path / "invalid.db")
    try:
        with pytest.raises(ValueError, match="exactly"):
            EvolutionCoordinator(core, ledger, handlers={"hypothesis": lambda payload: payload})
    finally:
        core.shutdown()


def test_interrupted_plan_can_be_explicitly_recovered_and_resumed(tmp_path):
    core, _, coordinator = make_coordinator(tmp_path)
    try:
        plan = coordinator.create_plan(
            owner_id="owner-a", component="storage",
            hypothesis="Recover interrupted role work safely.",
            baseline_commit="base", candidate_ref="candidate",
            target_metric="operations_per_second",
        )
        interrupted = plan.tasks[0]
        coordinator.journal.claim(interrupted.task_id, owner_id="owner-a")
        with pytest.raises(ValueError, match="confirmation"):
            coordinator.recover_interrupted(plan.plan_id, owner_id="owner-a")
        coordinator.recover_interrupted(
            plan.plan_id, owner_id="owner-a", confirm_at_least_once=True
        )
        resumed = coordinator.resume_pending(plan, owner_id="owner-a")
        assert len(resumed) == 5
        for item in resumed:
            item.future.result(timeout=3)
        states = coordinator.task_status(plan.plan_id, owner_id="owner-a")
        assert all(item.status == "completed" for item in states)
        assert next(item for item in states if item.task_id == interrupted.task_id).attempts == 2
    finally:
        core.shutdown()


def test_persisted_plan_is_restored_and_resumed_after_coordinator_restart(tmp_path):
    core, ledger, first = make_coordinator(tmp_path)
    plan = first.create_plan(
        owner_id="owner-a", component="storage",
        hypothesis="Resume durable work after restart.",
        baseline_commit="base", candidate_ref="candidate",
        target_metric="operations_per_second",
    )
    interrupted = plan.tasks[0]
    first.journal.claim(interrupted.task_id, owner_id="owner-a")
    core.shutdown()

    restarted_core = AICoreOne(max_workers=3, max_pending=12)
    handlers = {
        role: (lambda payload: {
            "role": payload["role"], "run_id": payload["run_id"], "restored": True
        })
        for role in ROLE_DESCRIPTIONS
    }
    restarted = EvolutionCoordinator(
        restarted_core, EvolutionLedger(tmp_path / "coordinator.db"),
        handlers=handlers, max_workers=2, max_pending=10,
    )
    try:
        restored = restarted.restore_plan(plan.plan_id, owner_id="owner-a")
        assert restored == plan
        with pytest.raises(ValueError, match="confirmation"):
            restarted.recover_interrupted(plan.plan_id, owner_id="owner-a")
        restarted.recover_interrupted(
            plan.plan_id, owner_id="owner-a", confirm_at_least_once=True
        )
        resumed = restarted.resume_pending(restored, owner_id="owner-a")
        assert len(resumed) == 5
        for item in resumed:
            item.future.result(timeout=3)
        states = restarted.task_status(plan.plan_id, owner_id="owner-a")
        assert all(item.status == "completed" for item in states)
        assert next(item for item in states if item.task_id == interrupted.task_id).attempts == 2
    finally:
        restarted_core.shutdown()


def test_restore_plan_rejects_another_owner_and_unknown_plan(tmp_path):
    core, _, coordinator = make_coordinator(tmp_path)
    try:
        plan = coordinator.create_plan(
            owner_id="owner-a", component="storage",
            hypothesis="Check owner isolation during restore.",
            baseline_commit="base", candidate_ref="candidate",
            target_metric="operations_per_second",
        )
        with pytest.raises(KeyError, match="not found"):
            coordinator.restore_plan(plan.plan_id, owner_id="owner-b")
        with pytest.raises(KeyError, match="not found"):
            coordinator.restore_plan("missing-plan", owner_id="owner-a")
    finally:
        core.shutdown()


def test_failed_role_can_be_explicitly_retried_after_plan_restore(tmp_path):
    core, ledger, coordinator = make_coordinator(tmp_path)
    plan = coordinator.create_plan(
        owner_id="owner-a", component="storage",
        hypothesis="Retry an explicitly failed role.",
        baseline_commit="base", candidate_ref="candidate",
        target_metric="operations_per_second",
    )
    first_task = plan.tasks[0]
    coordinator.journal.claim(first_task.task_id, owner_id="owner-a")
    coordinator.journal.fail(
        first_task.task_id, owner_id="owner-a", error="simulated transient failure"
    )
    core.shutdown()

    restarted_core = AICoreOne(max_workers=3, max_pending=12)
    handlers = {
        role: (lambda payload: {"role": payload["role"], "retry": True})
        for role in ROLE_DESCRIPTIONS
    }
    restarted = EvolutionCoordinator(
        restarted_core, EvolutionLedger(tmp_path / "coordinator.db"),
        handlers=handlers, max_workers=2, max_pending=10,
    )
    try:
        with pytest.raises(ValueError, match="confirmation"):
            restarted.retry_failed(plan.plan_id, owner_id="owner-a")
        resumed = restarted.retry_failed(
            plan.plan_id, owner_id="owner-a", confirm_at_least_once=True
        )
        assert len(resumed) == 5
        for item in resumed:
            item.future.result(timeout=3)
        state = next(
            item for item in restarted.task_status(plan.plan_id, owner_id="owner-a")
            if item.task_id == first_task.task_id
        )
        assert state.status == "completed"
        assert state.attempts == 2
    finally:
        restarted_core.shutdown()



def test_candidate_result_requires_independent_verification_quorum(tmp_path):
    core, _, coordinator = make_coordinator(tmp_path)
    try:
        candidate = {"change": "bounded optimization", "tests": ["unit", "regression"]}
        digest = canonical_result_digest(candidate)
        blocked = coordinator.verify_candidate_result(
            producer_id="candidate-agent",
            result=candidate,
            reviews=[AgentReview("reviewer-a", digest, "approve", "reviewed tests")],
        )
        assert blocked.status == "insufficient_reviews"
        assert not blocked.verified

        accepted = coordinator.verify_candidate_result(
            producer_id="candidate-agent",
            result=candidate,
            reviews=[
                AgentReview("reviewer-a", digest, "approve", "reviewed tests"),
                AgentReview("reviewer-b", digest, "approve", "independently reproduced"),
            ],
        )
        assert accepted.verified
        assert accepted.status == "verified"
    finally:
        core.shutdown()


def test_candidate_result_rejection_blocks_coordinator_acceptance(tmp_path):
    core, _, coordinator = make_coordinator(tmp_path)
    try:
        candidate = {"change": "unsafe optimization"}
        digest = canonical_result_digest(candidate)
        report = coordinator.verify_candidate_result(
            producer_id="candidate-agent",
            result=candidate,
            reviews=[
                AgentReview("reviewer-a", digest, "approve", "reviewed"),
                AgentReview("reviewer-b", digest, "reject", "reproduced regression"),
            ],
        )
        assert report.status == "rejected"
        assert not report.verified
    finally:
        core.shutdown()
