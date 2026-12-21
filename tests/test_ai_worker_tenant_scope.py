from types import SimpleNamespace

from worldcore.ai.worker import TaskWorker
from worldcore.database import TaskStore


class FakeOrchestrator:
    def generate(self, request):
        return SimpleNamespace(text=f"generated:{request.prompt}")


def test_tenant_worker_preserves_scope_through_claim_and_completion(tmp_path):
    store = TaskStore(tmp_path / "worker-tenant.db")
    local = store.create_task(prompt="local", provider="local", model="test")
    tenant = store.create_task(
        prompt="tenant", provider="local", model="test", tenant_id="org-a"
    )
    worker = TaskWorker(store, FakeOrchestrator())

    assert worker.run_task(tenant["task_id"]) is None
    assert store.get_task(tenant["task_id"], tenant_id="org-a")["status"] == "queued"

    completed = worker.run_task(tenant["task_id"], tenant_id="org-a")
    assert completed is not None
    assert completed["status"] == "succeeded"
    assert completed["tenant_id"] == "org-a"
    assert completed["result"] == "generated:tenant"

    local_completed = worker.run_task(local["task_id"])
    assert local_completed is not None
    assert local_completed["status"] == "succeeded"
    assert local_completed["tenant_id"] is None
