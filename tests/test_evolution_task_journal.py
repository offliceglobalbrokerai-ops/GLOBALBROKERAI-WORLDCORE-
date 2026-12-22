from dataclasses import dataclass
import sqlite3

import pytest

from worldcore.ai.evolution_task_journal import EvolutionTaskJournal


@dataclass(frozen=True)
class Task:
    task_id: str
    role: str
    run_id: str
    capability: str
    payload: dict


def tasks():
    return (
        Task("task-1", "hypothesis", "run-1", "hypothesis", {"value": 1}),
        Task("task-2", "security_review", "run-2", "security_review", {"value": 2}),
    )


def test_register_claim_complete_and_reopen_are_durable(tmp_path):
    path = tmp_path / "tasks.db"
    journal = EvolutionTaskJournal(path)
    journal.register_plan(plan_id="plan-1", owner_id="owner-a", tasks=tasks())
    claimed = journal.claim("task-1", owner_id="owner-a")
    assert claimed.status == "running"
    assert claimed.attempts == 1

    completed = journal.complete(
        "task-1", owner_id="owner-a", result={"approved_for_review": False}
    )
    assert completed.status == "completed"

    reopened = EvolutionTaskJournal(path)
    stored = reopened.list_tasks("plan-1", owner_id="owner-a")
    assert next(item for item in stored if item.task_id == "task-1").result == {
        "approved_for_review": False
    }
    assert next(item for item in stored if item.task_id == "task-2").status == "pending"


def test_owner_isolation_and_claim_state_are_enforced(tmp_path):
    journal = EvolutionTaskJournal(tmp_path / "tasks.db")
    journal.register_plan(plan_id="plan-1", owner_id="owner-a", tasks=tasks())
    assert journal.list_tasks("plan-1", owner_id="owner-b") == []
    with pytest.raises(KeyError, match="not found"):
        journal.claim("task-1", owner_id="owner-b")
    journal.claim("task-1", owner_id="owner-a")
    with pytest.raises(ValueError, match="running"):
        journal.claim("task-1", owner_id="owner-a")


def test_completion_is_idempotent_only_for_identical_result(tmp_path):
    journal = EvolutionTaskJournal(tmp_path / "tasks.db")
    journal.register_plan(plan_id="plan-1", owner_id="owner-a", tasks=tasks())
    journal.claim("task-1", owner_id="owner-a")
    first = journal.complete("task-1", owner_id="owner-a", result={"count": 3})
    second = journal.complete("task-1", owner_id="owner-a", result={"count": 3})
    assert first.result == second.result
    with pytest.raises(ValueError, match="immutable"):
        journal.complete("task-1", owner_id="owner-a", result={"count": 4})


def test_interrupted_tasks_require_explicit_at_least_once_confirmation(tmp_path):
    journal = EvolutionTaskJournal(tmp_path / "tasks.db")
    journal.register_plan(plan_id="plan-1", owner_id="owner-a", tasks=tasks())
    journal.claim("task-1", owner_id="owner-a")
    with pytest.raises(ValueError, match="confirmation"):
        journal.recover_interrupted("plan-1", owner_id="owner-a")
    recovered = journal.recover_interrupted(
        "plan-1", owner_id="owner-a", confirm_at_least_once=True
    )
    item = next(task for task in recovered if task.task_id == "task-1")
    assert item.status == "pending"
    assert item.attempts == 1
    assert item.error == "requeued_after_interruption"


def test_results_must_be_bounded_finite_json_and_failures_are_bounded(tmp_path):
    journal = EvolutionTaskJournal(tmp_path / "tasks.db")
    journal.register_plan(plan_id="plan-1", owner_id="owner-a", tasks=tasks())
    journal.claim("task-1", owner_id="owner-a")
    with pytest.raises(ValueError, match="finite JSON"):
        journal.complete("task-1", owner_id="owner-a", result={"bad": float("nan")})
    with pytest.raises(ValueError, match="32768-byte"):
        journal.complete("task-1", owner_id="owner-a", result={"large": "x" * 33000})
    failed = journal.fail("task-1", owner_id="owner-a", error="x" * 3000)
    assert failed.status == "failed"
    assert len(failed.error) == 2000


def test_duplicate_roles_and_ids_are_rejected_atomically(tmp_path):
    journal = EvolutionTaskJournal(tmp_path / "tasks.db")
    duplicate = (
        Task("task-1", "same", "run-1", "a", {}),
        Task("task-2", "same", "run-2", "b", {}),
    )
    with pytest.raises(ValueError, match="unique"):
        journal.register_plan(plan_id="plan-1", owner_id="owner-a", tasks=duplicate)
    assert journal.list_tasks("plan-1", owner_id="owner-a") == []


def test_database_connections_are_closed_after_operations(tmp_path):
    journal = EvolutionTaskJournal(tmp_path / "connection-lifecycle.db")
    connection = journal._connect()
    connection.close()
    with journal._managed_connection() as managed:
        managed.execute("SELECT 1")
        saved = managed
    with pytest.raises(sqlite3.ProgrammingError, match="closed"):
        saved.execute("SELECT 1")


def test_failed_tasks_require_explicit_confirmation_before_retry(tmp_path):
    journal = EvolutionTaskJournal(tmp_path / "retry.db")
    journal.register_plan(plan_id="plan-retry", owner_id="owner-a", tasks=tasks())
    journal.claim("task-1", owner_id="owner-a")
    journal.fail("task-1", owner_id="owner-a", error="temporary failure")
    with pytest.raises(ValueError, match="confirmation"):
        journal.retry_failed("plan-retry", owner_id="owner-a")
    pending = journal.retry_failed(
        "plan-retry", owner_id="owner-a", confirm_at_least_once=True
    )
    retried = next(item for item in pending if item.task_id == "task-1")
    assert retried.status == "pending"
    assert retried.attempts == 1
    assert retried.error == "retry_authorized_at_least_once"
