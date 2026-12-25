from dataclasses import dataclass
import sqlite3

import pytest

from worldcore.ai.orchestrator import AIOrchestrator
from worldcore.ai.providers import ProviderResponse, ProviderUnavailable
from worldcore.ai.worker import TaskWorker
from worldcore.database import TaskStore


@dataclass
class FakeProvider:
    name: str = "fake"

    def generate(self, prompt: str, *, model: str, timeout: float = 60.0) -> ProviderResponse:
        return ProviderResponse(text=f"done:{prompt}", provider=self.name, model=model)


def make_worker(path):
    store = TaskStore(path)
    orchestrator = AIOrchestrator()
    orchestrator.register_provider(FakeProvider())
    return store, TaskWorker(store, orchestrator)


def test_worker_claims_and_executes_one_task(tmp_path):
    store, worker = make_worker(tmp_path / "tasks.db")
    task = store.create_task(prompt="hello", provider="fake", model="test-model")
    completed = worker.run_once()
    assert completed["task_id"] == task["task_id"]
    assert completed["status"] == "succeeded"
    assert completed["result"] == "done:hello"
    assert worker.run_once() is None


def test_worker_fails_unknown_provider_without_fallback(tmp_path):
    store, worker = make_worker(tmp_path / "tasks.db")
    task = store.create_task(prompt="hello", provider="missing", model="x")
    completed = worker.run_task(task["task_id"])
    assert completed["status"] == "failed"
    assert completed["error"] == "NoProviderConfigured"


def test_worker_cannot_claim_task_twice(tmp_path):
    store, worker = make_worker(tmp_path / "tasks.db")
    task = store.create_task(prompt="hello", provider="fake", model="x")
    assert store.claim_task(task["task_id"])["status"] == "running"
    assert worker.run_task(task["task_id"]) is None



@dataclass
class FlakyProvider:
    name: str = "flaky"
    calls: int = 0

    def generate(self, prompt: str, *, model: str, timeout: float = 60.0) -> ProviderResponse:
        self.calls += 1
        if self.calls == 1:
            raise ProviderUnavailable("temporary local provider outage")
        return ProviderResponse(text=f"recovered:{prompt}", provider=self.name, model=model)


def test_transient_provider_failure_is_durably_requeued(tmp_path):
    store = TaskStore(tmp_path / "retry.db")
    provider = FlakyProvider()
    orchestrator = AIOrchestrator()
    orchestrator.register_provider(provider)
    worker = TaskWorker(store, orchestrator)
    task = store.create_task(prompt="hello", provider="flaky", model="small", max_attempts=2)

    first = worker.run_once()
    assert first["task_id"] == task["task_id"]
    assert first["status"] == "queued"
    assert first["attempt_count"] == 1
    assert first["error"] == "ProviderUnavailable"

    second = worker.run_once()
    assert second["status"] == "succeeded"
    assert second["attempt_count"] == 2
    assert second["result"] == "recovered:hello"


def test_expired_worker_lease_requeues_task(tmp_path):
    store, worker = make_worker(tmp_path / "lease.db")
    task = store.create_task(prompt="hello", provider="fake", model="small", max_attempts=2)
    claimed = store.claim_task(task["task_id"], lease_seconds=60)
    assert claimed["status"] == "running"
    assert claimed["attempt_count"] == 1

    with sqlite3.connect(store.database_path) as connection:
        connection.execute(
            "UPDATE tasks SET lease_expires_at = '2000-01-01T00:00:00.000Z' WHERE task_id = ?",
            (task["task_id"],),
        )

    completed = worker.run_once()
    assert completed["task_id"] == task["task_id"]
    assert completed["status"] == "succeeded"
    assert completed["attempt_count"] == 2


def test_expired_lease_exhausts_attempt_budget(tmp_path):
    store = TaskStore(tmp_path / "lease-limit.db")
    task = store.create_task(prompt="hello", provider="fake", model="small", max_attempts=1)
    store.claim_task(task["task_id"], lease_seconds=60)

    with sqlite3.connect(store.database_path) as connection:
        connection.execute(
            "UPDATE tasks SET lease_expires_at = '2000-01-01T00:00:00.000Z' WHERE task_id = ?",
            (task["task_id"],),
        )

    assert store.claim_task() is None
    expired = store.get_task(task["task_id"])
    assert expired["status"] == "failed"
    assert expired["error"] == "WorkerLeaseExpired"
    assert expired["lease_expires_at"] is None


def test_task_attempt_and_lease_limits_are_validated(tmp_path):
    store, _worker = make_worker(tmp_path / "limits.db")
    with pytest.raises(ValueError):
        store.create_task(prompt="hello", provider="fake", model="x", max_attempts=0)
    task = store.create_task(prompt="hello", provider="fake", model="x")
    with pytest.raises(ValueError):
        store.claim_task(task["task_id"], lease_seconds=0)



def test_expired_worker_cannot_overwrite_newer_claim(tmp_path):
    store = TaskStore(tmp_path / "fencing.db")
    task = store.create_task(prompt="hello", provider="fake", model="small", max_attempts=3)
    first_claim = store.claim_task(task["task_id"], lease_seconds=60)
    with sqlite3.connect(store.database_path) as connection:
        connection.execute(
            "UPDATE tasks SET lease_expires_at = '2000-01-01T00:00:00.000Z' WHERE task_id = ?",
            (task["task_id"],),
        )

    second_claim = store.claim_task(task["task_id"], lease_seconds=60)
    assert second_claim["lease_token"] != first_claim["lease_token"]
    assert store.set_task_state(
        task["task_id"], "succeeded", result="stale", lease_token=first_claim["lease_token"]
    ) is None
    assert store.retry_task(
        task["task_id"], error="stale", lease_token=first_claim["lease_token"]
    ) is None

    completed = store.set_task_state(
        task["task_id"], "succeeded", result="fresh", lease_token=second_claim["lease_token"]
    )
    assert completed["status"] == "succeeded"
    assert completed["result"] == "fresh"



def test_private_lease_token_is_not_returned_by_task_read_apis(tmp_path):
    store = TaskStore(tmp_path / "private-token.db")
    task = store.create_task(prompt="hello", provider="fake", model="small")
    assert "lease_token" not in task
    claimed = store.claim_task(task["task_id"])
    assert claimed["lease_token"]
    assert "lease_token" not in store.get_task(task["task_id"])
    assert all("lease_token" not in item for item in store.list_tasks())
    completed = store.set_task_state(
        task["task_id"], "succeeded", result="ok", lease_token=claimed["lease_token"]
    )
    assert "lease_token" not in completed
