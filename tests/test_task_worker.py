from dataclasses import dataclass
import sqlite3

import pytest

from worldcore.ai.orchestrator import AIOrchestrator
from worldcore.ai.providers import ProviderResponse, ProviderUnavailable
from worldcore.ai.subfunction_registry import SubfunctionDefinition, SubfunctionRegistry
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


def test_worker_runs_selected_subfunction_only_after_verification(tmp_path):
    store = TaskStore(tmp_path / "subfunction-task.db")
    orchestrator = AIOrchestrator()
    orchestrator.register_provider(FakeProvider())
    registry = SubfunctionRegistry(tmp_path / "subfunction-task.db")
    registry.register_catalogue([
        SubfunctionDefinition("ORC-0003", "ORC-01", "Intake validation")
    ])
    orchestrator.attach_subfunction_registry(registry)
    worker = TaskWorker(store, orchestrator)
    task = store.create_task(
        prompt="  hello  ", provider=" fake ", model=" test-model ",
        subfunction_id="ORC-0003",
    )

    blocked = worker.run_task(task["task_id"])
    assert blocked["status"] == "failed"
    assert blocked["error"] == "SubfunctionNotReady"

    registry.set_status(
        "ORC-0003", "implemented", actor_id="test",
        implementation_ref="worldcore/ai/capabilities.py",
    )
    registry.set_status(
        "ORC-0003", "verified", actor_id="test",
        implementation_ref="worldcore/ai/capabilities.py",
        test_ref="tests/test_ai_subfunction_handlers.py",
    )
    retry = store.create_task(
        prompt="  hello  ", provider=" fake ", model=" test-model ",
        subfunction_id="ORC-0003",
    )
    completed = worker.run_task(retry["task_id"])
    assert completed["status"] == "succeeded"
    assert completed["result"] == "done:hello"
    assert completed["subfunction_id"] == "ORC-0003"


def test_task_store_persists_optional_subfunction_id(tmp_path):
    store = TaskStore(tmp_path / "subfunction-column.db")
    task = store.create_task(
        prompt="hello", provider="fake", model="small", subfunction_id="ORC-0003"
    )
    assert task["subfunction_id"] == "ORC-0003"
    assert store.get_task(task["task_id"])["subfunction_id"] == "ORC-0003"
    assert store.list_tasks()[0]["subfunction_id"] == "ORC-0003"


def test_task_store_migrates_existing_database_for_subfunction_id(tmp_path):
    database = tmp_path / "legacy-tasks.db"
    with sqlite3.connect(database) as connection:
        connection.execute("""
            CREATE TABLE tasks (
                task_id TEXT PRIMARY KEY,
                prompt TEXT NOT NULL,
                provider TEXT NOT NULL,
                model TEXT NOT NULL,
                status TEXT NOT NULL,
                result TEXT,
                error TEXT,
                created_at TEXT,
                updated_at TEXT,
                tenant_id TEXT,
                owner_user_id TEXT,
                attempt_count INTEGER NOT NULL DEFAULT 0,
                max_attempts INTEGER NOT NULL DEFAULT 3,
                lease_expires_at TEXT,
                lease_token TEXT
            )
        """)
        connection.execute(
            "INSERT INTO tasks (task_id, prompt, provider, model, status) "
            "VALUES ('legacy-1', 'hello', 'fake', 'small', 'queued')"
        )

    store = TaskStore(database)
    migrated = store.get_task("legacy-1")
    assert migrated["subfunction_id"] is None
    created = store.create_task(
        prompt="new", provider="fake", model="small", subfunction_id="ORC-0003"
    )
    assert created["subfunction_id"] == "ORC-0003"


def test_every_worker_attempt_is_persisted_with_result(tmp_path):
    store, worker = make_worker(tmp_path / "run-history.db")
    task = store.create_task(
        prompt="hello", provider="fake", model="small", max_attempts=2
    )

    completed = worker.run_task(task["task_id"])
    assert completed["status"] == "succeeded"

    runs = store.list_task_runs(task["task_id"])
    assert len(runs) == 1
    assert runs[0]["attempt_number"] == 1
    assert runs[0]["status"] == "succeeded"
    assert runs[0]["provider"] == "fake"
    assert runs[0]["model"] == "small"
    assert runs[0]["result"] == "done:hello"
    assert runs[0]["error"] is None
    assert runs[0]["started_at"]
    assert runs[0]["ended_at"]


def test_transient_retries_are_kept_as_separate_run_records(tmp_path):
    store = TaskStore(tmp_path / "retry-run-history.db")
    provider = FlakyProvider()
    orchestrator = AIOrchestrator()
    orchestrator.register_provider(provider)
    worker = TaskWorker(store, orchestrator)
    task = store.create_task(
        prompt="hello", provider="flaky", model="small", max_attempts=2
    )

    first = worker.run_once()
    assert first["status"] == "queued"
    second = worker.run_once()
    assert second["status"] == "succeeded"

    runs = store.list_task_runs(task["task_id"])
    assert [run["attempt_number"] for run in runs] == [2, 1]
    assert [run["status"] for run in runs] == ["succeeded", "retried"]
    assert runs[1]["error"] == "ProviderUnavailable"


def test_expired_running_attempt_is_saved_as_abandoned(tmp_path):
    store = TaskStore(tmp_path / "abandoned-run-history.db")
    task = store.create_task(
        prompt="hello", provider="fake", model="small", max_attempts=2
    )
    first = store.claim_task(task["task_id"], lease_seconds=60)

    with sqlite3.connect(store.database_path) as connection:
        connection.execute(
            "UPDATE tasks SET lease_expires_at = '2000-01-01T00:00:00.000Z' "
            "WHERE task_id = ?", (task["task_id"],)
        )

    second = store.claim_task(task["task_id"], lease_seconds=60)
    assert second is not None
    assert second["lease_token"] != first["lease_token"]
    runs = store.list_task_runs(task["task_id"])
    assert len(runs) == 2
    assert runs[1]["status"] == "running"
    assert runs[1]["attempt_number"] == 2
    assert runs[0]["status"] == "abandoned"
    assert runs[0]["error"] == "WorkerLeaseExpired"


def test_task_run_history_is_scoped_to_owner_and_tenant(tmp_path):
    store = TaskStore(tmp_path / "scoped-run-history.db")
    personal = store.create_task(
        prompt="p", provider="fake", model="small", owner_user_id="user-a"
    )
    tenant = store.create_task(
        prompt="t", provider="fake", model="small",
        tenant_id="org-a", owner_user_id="user-a",
    )
    personal_claim = store.claim_task(personal["task_id"])
    store.set_task_state(
        personal["task_id"], "succeeded", result="personal-result",
        lease_token=personal_claim["lease_token"],
    )
    tenant_claim = store.claim_task(tenant["task_id"])
    store.set_task_state(
        tenant["task_id"], "succeeded", result="tenant-result",
        lease_token=tenant_claim["lease_token"],
    )

    assert store.list_task_runs(
        personal["task_id"], owner_user_id="user-b"
    ) == []
    assert store.list_task_runs(
        tenant["task_id"], tenant_id="org-b"
    ) == []
    assert store.list_task_runs(
        tenant["task_id"], tenant_id="org-a"
    )[0]["result"] == "tenant-result"
