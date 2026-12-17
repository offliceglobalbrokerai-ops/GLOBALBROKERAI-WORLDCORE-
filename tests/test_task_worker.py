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
