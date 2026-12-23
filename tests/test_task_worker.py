from dataclasses import dataclass

from worldcore.ai.orchestrator import AIOrchestrator
from worldcore.ai.providers import ProviderResponse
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


def test_stale_worker_lease_can_be_recovered_and_old_claim_is_fenced(tmp_path):
    store, worker = make_worker(tmp_path / "tasks-recovery.db")
    task = store.create_task(prompt="recover me", provider="fake", model="test-model")
    first_claim = store.claim_task(task["task_id"])
    old_token = first_claim["claim_token"]

    with store._lock, store._connect() as connection:
        connection.execute(
            "UPDATE tasks SET claimed_at = '2000-01-01T00:00:00.000Z' WHERE task_id = ?",
            (task["task_id"],),
        )

    assert worker.recover_stale_tasks(stale_after_seconds=60) == 1
    second_claim = store.claim_task(task["task_id"])
    assert second_claim["claim_token"] != old_token
    assert store.renew_task_lease(
        task["task_id"], old_token, lease_timeout_seconds=60
    ) is False
    assert store.set_task_state(
        task["task_id"], "succeeded", result="late result", claim_token=old_token
    ) is None

    completed = store.set_task_state(
        task["task_id"], "succeeded", result="fresh result",
        claim_token=second_claim["claim_token"],
    )
    assert completed["status"] == "succeeded"
    assert completed["result"] == "fresh result"
    assert completed["claim_token"] is None


def test_stale_task_recovery_rejects_invalid_lease_age(tmp_path):
    import pytest

    store, _ = make_worker(tmp_path / "tasks-recovery-validation.db")
    with pytest.raises(ValueError, match="between 1 and 604800"):
        store.recover_stale_tasks(0)


def test_lease_heartbeat_accepts_only_the_current_claim_token(tmp_path):
    store, _ = make_worker(tmp_path / "task-heartbeat.db")
    task = store.create_task(prompt="heartbeat", provider="fake", model="x")
    claim = store.claim_task(task["task_id"])
    assert store.renew_task_lease(task["task_id"], claim["claim_token"]) is True
    assert store.renew_task_lease(task["task_id"], "stale-token") is False


def test_active_worker_heartbeat_prevents_stale_recovery(tmp_path):
    import time
    from threading import Thread

    class SlowProvider(FakeProvider):
        def generate(self, prompt: str, *, model: str, timeout: float = 60.0) -> ProviderResponse:
            time.sleep(1.5)
            return super().generate(prompt, model=model, timeout=timeout)

    store = TaskStore(tmp_path / "tasks-heartbeat-active.db")
    orchestrator = AIOrchestrator()
    orchestrator.register_provider(SlowProvider())
    worker = TaskWorker(store, orchestrator, lease_timeout_seconds=1)
    task = store.create_task(prompt="long call", provider="fake", model="test-model")
    completed = []
    thread = Thread(target=lambda: completed.append(worker.run_task(task["task_id"])))
    thread.start()
    time.sleep(1.2)
    assert store.recover_stale_tasks(stale_after_seconds=1) == 0
    thread.join(timeout=3)
    assert not thread.is_alive()
    assert completed[0]["status"] == "succeeded"



def test_worker_claim_is_scoped_to_requested_tenant(tmp_path):
    store, worker = make_worker(tmp_path / "tenant-task-claim.db")
    task = store.create_task(
        prompt="tenant private", provider="fake", model="x", tenant_id="org-a"
    )

    assert worker.run_task(task["task_id"], tenant_id="org-b") is None
    assert store.get_task(task["task_id"], tenant_id="org-a")["status"] == "queued"

    completed = worker.run_task(task["task_id"], tenant_id="org-a")
    assert completed["status"] == "succeeded"
    assert completed["result"] == "done:tenant private"


def test_default_recovery_age_matches_configured_worker_lease(tmp_path):
    store = TaskStore(tmp_path / "tasks-custom-lease.db")
    orchestrator = AIOrchestrator()
    orchestrator.register_provider(FakeProvider())
    worker = TaskWorker(store, orchestrator, lease_timeout_seconds=3600)
    task = store.create_task(prompt="active", provider="fake", model="x")
    store.claim_task(task["task_id"])

    with store._lock, store._connect() as connection:
        connection.execute(
            "UPDATE tasks SET claimed_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now', '-1200 seconds') WHERE task_id = ?",
            (task["task_id"],),
        )

    # A fixed 900-second recovery default would incorrectly steal this 3600-second lease.
    assert worker.recover_stale_tasks() == 0
    assert store.get_task(task["task_id"])["status"] == "running"


def test_global_worker_cannot_claim_or_run_tenant_tasks(tmp_path):
    store, worker = make_worker(tmp_path / "tenant-queue-isolation.db")
    tenant_task = store.create_task(
        prompt="organization work", provider="fake", model="x", tenant_id="org-secret"
    )

    assert worker.run_task(tenant_task["task_id"]) is None
    assert worker.run_once() is None
    assert store.get_task(tenant_task["task_id"], tenant_id="org-secret")["status"] == "queued"

    completed = worker.run_task(tenant_task["task_id"], tenant_id="org-secret")
    assert completed["status"] == "succeeded"


def test_worker_rejects_boolean_lease_timeout(tmp_path):
    import pytest

    store = TaskStore(tmp_path / "boolean-lease.db")
    orchestrator = AIOrchestrator()
    with pytest.raises(ValueError, match="between 1 and 604800"):
        TaskWorker(store, orchestrator, lease_timeout_seconds=True)


def test_worker_refuses_completion_after_heartbeat_reports_lost_lease(tmp_path):
    import time
    import pytest

    class LeaseLossStore(TaskStore):
        def renew_task_lease(
            self, task_id: str, claim_token: str, *, lease_timeout_seconds: int = 900
        ) -> bool:
            return False

    class SlowProvider(FakeProvider):
        def generate(self, prompt: str, *, model: str, timeout: float = 60.0) -> ProviderResponse:
            time.sleep(0.7)
            return super().generate(prompt, model=model, timeout=timeout)

    store = LeaseLossStore(tmp_path / "lost-lease.db")
    orchestrator = AIOrchestrator()
    orchestrator.register_provider(SlowProvider())
    worker = TaskWorker(store, orchestrator, lease_timeout_seconds=1)
    task = store.create_task(prompt="must not commit", provider="fake", model="x")

    with pytest.raises(RuntimeError, match="lease was lost"):
        worker.run_task(task["task_id"])

    persisted = store.get_task(task["task_id"])
    assert persisted["status"] == "running"
    assert persisted["result"] is None



def test_expired_lease_cannot_be_renewed_before_recovery(tmp_path):
    store = TaskStore(tmp_path / "expired-heartbeat.db")
    task = store.create_task(prompt="expired", provider="fake", model="x")
    claim = store.claim_task(task["task_id"])
    with store._lock, store._connect() as connection:
        connection.execute(
            "UPDATE tasks SET claimed_at = '2000-01-01T00:00:00.000Z' WHERE task_id = ?",
            (task["task_id"],),
        )

    assert store.renew_task_lease(
        task["task_id"], claim["claim_token"], lease_timeout_seconds=60
    ) is False
    assert store.get_task(task["task_id"])["status"] == "running"
    assert store.recover_stale_tasks(stale_after_seconds=60) == 1
    assert store.get_task(task["task_id"])["status"] == "queued"


def test_expired_claim_cannot_be_revived_with_worker_lease_policy(tmp_path):
    store = TaskStore(tmp_path / "expired-custom-heartbeat.db")
    task = store.create_task(prompt="expired custom", provider="fake", model="x")
    claim = store.claim_task(task["task_id"])
    with store._lock, store._connect() as connection:
        connection.execute(
            "UPDATE tasks SET claimed_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now', '-120 seconds') WHERE task_id = ?",
            (task["task_id"],),
        )

    assert store.renew_task_lease(
        task["task_id"], claim["claim_token"], lease_timeout_seconds=60
    ) is False
    assert store.renew_task_lease(
        task["task_id"], claim["claim_token"], lease_timeout_seconds=300
    ) is True


def test_concurrent_recovery_and_renewal_cannot_revive_expired_claim(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    database = tmp_path / "concurrent-expired-lease.db"
    store_a = TaskStore(database)
    store_b = TaskStore(database)
    task = store_a.create_task(prompt="race", provider="fake", model="x")
    claim = store_a.claim_task(task["task_id"])
    with store_a._lock, store_a._connect() as connection:
        connection.execute(
            "UPDATE tasks SET claimed_at = '2000-01-01T00:00:00.000Z' WHERE task_id = ?",
            (task["task_id"],),
        )

    start = Barrier(2)

    def renew():
        start.wait()
        return store_a.renew_task_lease(
            task["task_id"], claim["claim_token"], lease_timeout_seconds=1
        )

    def recover():
        start.wait()
        return store_b.recover_stale_tasks(stale_after_seconds=1)

    with ThreadPoolExecutor(max_workers=2) as pool:
        renewal = pool.submit(renew)
        recovery = pool.submit(recover)
        renewed = renewal.result(timeout=5)
        recovered = recovery.result(timeout=5)

    assert renewed is False
    assert recovered == 1
    assert store_a.get_task(task["task_id"])["status"] == "queued"


def test_lease_renewal_rejects_invalid_timeout_values(tmp_path):
    import pytest

    store = TaskStore(tmp_path / "invalid-heartbeat-timeout.db")
    task = store.create_task(prompt="timeout", provider="fake", model="x")
    claim = store.claim_task(task["task_id"])
    for invalid in (0, -1, 604801, True, 1.5, "60", None):
        with pytest.raises(ValueError, match="between 1 and 604800"):
            store.renew_task_lease(
                task["task_id"], claim["claim_token"],
                lease_timeout_seconds=invalid,
            )


def test_worker_bounds_heartbeat_join_for_long_lease(tmp_path, monkeypatch):
    import pytest
    import worldcore.ai.worker as worker_module

    joined_with = []
    instances = []

    class StuckHeartbeat:
        def __init__(self, *args, **kwargs):
            instances.append(self)

        def start(self):
            return None

        def join(self, timeout=None):
            joined_with.append(timeout)

        def is_alive(self):
            return True

    monkeypatch.setattr(worker_module, "Thread", StuckHeartbeat)
    store, worker = make_worker(tmp_path / "long-lease-heartbeat.db")
    worker.lease_timeout_seconds = 604800
    task = store.create_task(prompt="bounded shutdown", provider="fake", model="x")

    with pytest.raises(RuntimeError, match="lease was lost"):
        worker.run_task(task["task_id"])

    assert len(instances) == 1
    assert joined_with[0] <= 5.0

def test_expired_claim_cannot_complete_before_stale_recovery(tmp_path):
    store = TaskStore(tmp_path / "expired-completion.db")
    task = store.create_task(prompt="late", provider="fake", model="x")
    claim = store.claim_task(task["task_id"])
    with store._lock, store._connect() as connection:
        connection.execute(
            "UPDATE tasks SET claimed_at = '2000-01-01T00:00:00.000Z' WHERE task_id = ?",
            (task["task_id"],),
        )

    completed = store.set_task_state(
        task["task_id"], "succeeded", result="stale result",
        claim_token=claim["claim_token"], lease_timeout_seconds=60,
    )
    assert completed is None
    persisted = store.get_task(task["task_id"])
    assert persisted["status"] == "running"
    assert persisted["result"] is None
    assert store.recover_stale_tasks(stale_after_seconds=60) == 1

