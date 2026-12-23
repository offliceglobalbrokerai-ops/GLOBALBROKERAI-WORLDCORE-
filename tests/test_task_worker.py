from dataclasses import dataclass

import pytest

from worldcore.ai.orchestrator import AIOrchestrator
from worldcore.ai.providers import ProviderResponse
from worldcore.ai.worker import TaskWorker
from worldcore.database import TaskStore


@dataclass
class FakeProvider:
    name: str = "fake"
    last_timeout: float | None = None

    def generate(self, prompt: str, *, model: str, timeout: float = 60.0) -> ProviderResponse:
        self.last_timeout = timeout
        return ProviderResponse(text=f"done:{prompt}", provider=self.name, model=model)


def make_worker(path, *, request_timeout=60.0):
    store = TaskStore(path)
    orchestrator = AIOrchestrator()
    provider = FakeProvider()
    orchestrator.register_provider(provider)
    return store, TaskWorker(store, orchestrator, request_timeout=request_timeout), provider


def test_worker_claims_and_executes_one_task(tmp_path):
    store, worker, _provider = make_worker(tmp_path / "tasks.db")
    task = store.create_task(prompt="hello", provider="fake", model="test-model")
    completed = worker.run_once()
    assert completed["task_id"] == task["task_id"]
    assert completed["status"] == "succeeded"
    assert completed["result"] == "done:hello"
    assert completed["attempt_count"] == 1
    assert completed["lease_token"] is None
    assert completed["lease_expires_at"] is None
    assert worker.run_once() is None


def test_worker_fails_unknown_provider_without_fallback(tmp_path):
    store, worker, _provider = make_worker(tmp_path / "tasks.db")
    task = store.create_task(prompt="hello", provider="missing", model="x")
    completed = worker.run_task(task["task_id"])
    assert completed["status"] == "failed"
    assert completed["error"] == "NoProviderConfigured"


def test_worker_cannot_claim_task_twice(tmp_path):
    store, worker, _provider = make_worker(tmp_path / "tasks.db")
    task = store.create_task(prompt="hello", provider="fake", model="x")
    assert store.claim_task(task["task_id"])["status"] == "running"
    assert worker.run_task(task["task_id"]) is None



def test_worker_passes_configured_timeout_to_provider(tmp_path):
    store, worker, provider = make_worker(
        tmp_path / "timeout.db", request_timeout=17.5
    )
    store.create_task(prompt="hello", provider="fake", model="test-model")

    result = worker.run_once()

    assert result["status"] == "succeeded"
    assert provider.last_timeout == 17.5


@pytest.mark.parametrize("timeout", [0, -1, float("inf"), float("nan"), True, 10**10000])
def test_worker_rejects_invalid_request_timeout(tmp_path, timeout):
    store = TaskStore(tmp_path / "invalid-timeout.db")
    orchestrator = AIOrchestrator()
    with pytest.raises(ValueError, match="finite positive"):
        TaskWorker(store, orchestrator, request_timeout=timeout)
    orchestrator.shutdown()



def test_worker_rejects_lease_not_longer_than_request_timeout(tmp_path):
    store = TaskStore(tmp_path / "lease-config.db")
    orchestrator = AIOrchestrator()
    with pytest.raises(ValueError, match="greater than request_timeout"):
        TaskWorker(
            store, orchestrator, request_timeout=30, lease_seconds=30
        )
    orchestrator.shutdown()



def test_worker_applies_configured_maximum_recovery_attempts(tmp_path):
    store = TaskStore(tmp_path / "worker-retry-limit.db")
    orchestrator = AIOrchestrator()
    worker = TaskWorker(
        store, orchestrator, request_timeout=5, lease_seconds=10,
        max_attempts=1,
    )
    task = store.create_task(prompt="x", provider="missing", model="test")
    first = store.claim_task(
        task["task_id"], lease_seconds=10, max_attempts=1
    )
    assert first["attempt_count"] == 1
    with store._connect() as connection:
        connection.execute(
            "UPDATE tasks SET lease_expires_at=0 WHERE task_id=?",
            (task["task_id"],),
        )

    assert worker.run_task(task["task_id"]) is None
    assert store.get_task(task["task_id"])["error"] == "LeaseExpiredMaxAttempts"
    orchestrator.shutdown()


def test_worker_rejects_invalid_max_attempts(tmp_path):
    store = TaskStore(tmp_path / "worker-invalid-retries.db")
    orchestrator = AIOrchestrator()
    with pytest.raises(ValueError, match="max_attempts"):
        TaskWorker(store, orchestrator, max_attempts=0)
    orchestrator.shutdown()



@pytest.mark.parametrize("limit", [0, -1, 65, True, 1.5])
def test_worker_rejects_invalid_per_scope_concurrency_limit(tmp_path, limit):
    store = TaskStore(tmp_path / "invalid-scope-concurrency.db")
    orchestrator = AIOrchestrator()
    try:
        with pytest.raises(ValueError, match="max_running_per_scope"):
            TaskWorker(store, orchestrator, max_running_per_scope=limit)
    finally:
        orchestrator.shutdown()



def test_worker_retries_transient_provider_failure_then_succeeds(tmp_path):
    class FlakyProvider(FakeProvider):
        calls: int = 0

        def generate(self, prompt, *, model, timeout=60.0):
            self.calls += 1
            if self.calls == 1:
                from worldcore.ai.providers import ProviderUnavailable
                raise ProviderUnavailable("temporary outage")
            return ProviderResponse(
                text=f"recovered:{prompt}", provider=self.name, model=model
            )

    store = TaskStore(tmp_path / "worker-retry.db")
    orchestrator = AIOrchestrator()
    provider = FlakyProvider()
    orchestrator.register_provider(provider)
    worker = TaskWorker(
        store, orchestrator, request_timeout=5, lease_seconds=10,
        retry_base_seconds=0, retry_max_seconds=0,
    )
    task = store.create_task(prompt="retry me", provider="fake", model="test")
    first = worker.run_once()
    assert first["task_id"] == task["task_id"]
    assert first["status"] == "queued"
    assert first["attempt_count"] == 1
    second = worker.run_once()
    assert second["status"] == "succeeded"
    assert second["attempt_count"] == 2
    assert second["result"] == "recovered:retry me"
    orchestrator.shutdown()


def test_worker_dead_letters_after_transient_retry_exhaustion(tmp_path):
    class AlwaysUnavailable(FakeProvider):
        def generate(self, prompt, *, model, timeout=60.0):
            from worldcore.ai.providers import ProviderUnavailable
            raise ProviderUnavailable("offline")

    store = TaskStore(tmp_path / "worker-dead-letter.db")
    orchestrator = AIOrchestrator()
    orchestrator.register_provider(AlwaysUnavailable())
    worker = TaskWorker(
        store, orchestrator, request_timeout=5, lease_seconds=10,
        max_attempts=2, retry_base_seconds=0, retry_max_seconds=0,
    )
    task = store.create_task(
        prompt="will fail", provider="fake", model="test", owner_id="worker-owner"
    )
    assert worker.run_once()["status"] == "queued"
    failed = worker.run_once()
    assert failed["status"] == "failed"
    assert failed["error"] == "ProviderUnavailable"
    assert len(store.list_dead_letters(owner_id="worker-owner")) == 1
    orchestrator.shutdown()


def test_worker_honors_cancel_requested_during_provider_call(tmp_path):
    store = TaskStore(tmp_path / "worker-cancel.db")
    task = store.create_task(
        prompt="cancel me", provider="fake", model="test", owner_id="cancel-owner"
    )

    class CancellingProvider(FakeProvider):
        def generate(self, prompt, *, model, timeout=60.0):
            store.request_task_cancel(task["task_id"], owner_id="cancel-owner")
            return ProviderResponse(text="late result", provider=self.name, model=model)

    orchestrator = AIOrchestrator()
    orchestrator.register_provider(CancellingProvider())
    worker = TaskWorker(store, orchestrator, request_timeout=5, lease_seconds=10)
    result = worker.run_task(task["task_id"], owner_id="cancel-owner")
    assert result["status"] == "failed"
    assert result["error"] == "TaskCancelled"
    assert result["result"] is None
    orchestrator.shutdown()



@pytest.mark.parametrize(
    ("base", "maximum"),
    [(-1, 10), (float("nan"), 10), (5, 4), (0, 86_401), (True, 10)],
)
def test_worker_rejects_invalid_retry_backoff(tmp_path, base, maximum):
    store = TaskStore(tmp_path / "invalid-retry-policy.db")
    orchestrator = AIOrchestrator()
    try:
        with pytest.raises(ValueError, match="retry_"):
            TaskWorker(
                store, orchestrator, retry_base_seconds=base,
                retry_max_seconds=maximum,
            )
    finally:
        orchestrator.shutdown()
