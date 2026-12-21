import pytest

from worldcore.database import TaskStore


def test_task_store_persists_and_reads_tasks(tmp_path) -> None:
    path = tmp_path / "worldcore.sqlite3"
    store = TaskStore(path)
    created = store.create_task(prompt="hello", provider="ollama", model="qwen")
    assert created["status"] == "queued"
    assert created["prompt"] == "hello"

    reopened = TaskStore(path)
    assert reopened.get_task(created["task_id"]) == created
    assert reopened.list_tasks()[0]["task_id"] == created["task_id"]


def test_task_store_returns_none_for_unknown_id(tmp_path) -> None:
    assert TaskStore(tmp_path / "tasks.db").get_task("missing") is None


def test_task_store_claims_and_records_execution_result(tmp_path) -> None:
    store = TaskStore(tmp_path / "tasks.db")
    task = store.create_task(prompt="hello", provider="ollama", model="qwen")
    running = store.claim_task(task["task_id"])
    assert running["status"] == "running"
    finished = store.set_task_state(task["task_id"], "succeeded", result="hello world")
    assert finished["result"] == "hello world"
    assert store.set_task_state(task["task_id"], "failed", error="late") is None


def test_task_state_cannot_skip_running_or_reopen_terminal_task(tmp_path):
    store = TaskStore(tmp_path / "tasks.db")
    task = store.create_task(prompt="hello", provider="ollama", model="qwen")
    with pytest.raises(ValueError):
        store.set_task_state(task["task_id"], "succeeded", result="skipped")
    assert store.claim_task(task["task_id"])["status"] == "running"
    assert store.set_task_state(task["task_id"], "succeeded", result="ok")["status"] == "succeeded"
    assert store.claim_task(task["task_id"]) is None


def test_local_free_core_scope_cannot_read_claim_or_complete_tenant_tasks(tmp_path):
    store = TaskStore(tmp_path / "scoped-tasks.db")
    local = store.create_task(prompt="local", provider="local", model="test")
    tenant = store.create_task(
        prompt="private tenant", provider="local", model="test", tenant_id="org-a"
    )

    assert [row["task_id"] for row in store.list_tasks()] == [local["task_id"]]
    assert store.get_task(tenant["task_id"]) is None
    assert store.claim_task(tenant["task_id"]) is None

    claimed_tenant = store.claim_task(tenant["task_id"], tenant_id="org-a")
    assert claimed_tenant is not None
    assert claimed_tenant["tenant_id"] == "org-a"
    assert store.set_task_state(tenant["task_id"], "succeeded", result="wrong-scope") is None
    completed = store.set_task_state(
        tenant["task_id"], "succeeded", result="tenant-result", tenant_id="org-a"
    )
    assert completed is not None
    assert completed["result"] == "tenant-result"


def test_local_worker_claims_only_unassigned_tasks(tmp_path):
    store = TaskStore(tmp_path / "scoped-worker.db")
    local = store.create_task(prompt="local", provider="local", model="test")
    store.create_task(
        prompt="tenant", provider="local", model="test", tenant_id="org-a"
    )

    claimed = store.claim_task()
    assert claimed is not None
    assert claimed["task_id"] == local["task_id"]
    assert claimed["tenant_id"] is None
    assert store.claim_task() is None
