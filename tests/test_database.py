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
    finished = store.set_task_state(
        task["task_id"], "succeeded", result="hello world",
        claim_token=running["claim_token"],
    )
    assert finished["result"] == "hello world"
    assert store.set_task_state(
        task["task_id"], "failed", error="late", claim_token=running["claim_token"]
    ) is None


def test_task_state_cannot_skip_running_or_reopen_terminal_task(tmp_path):
    store = TaskStore(tmp_path / "tasks.db")
    task = store.create_task(prompt="hello", provider="ollama", model="qwen")
    with pytest.raises(ValueError):
        store.set_task_state(task["task_id"], "succeeded", result="skipped", claim_token="not-claimed")
    running = store.claim_task(task["task_id"])
    assert running["status"] == "running"
    assert store.set_task_state(
        task["task_id"], "succeeded", result="ok", claim_token=running["claim_token"]
    )["status"] == "succeeded"
    assert store.claim_task(task["task_id"]) is None


def test_task_completion_requires_the_current_claim_token(tmp_path):
    store = TaskStore(tmp_path / "task-token-required.db")
    task = store.create_task(prompt="hello", provider="ollama", model="qwen")
    store.claim_task(task["task_id"])
    with pytest.raises(TypeError):
        store.set_task_state(task["task_id"], "succeeded", result="unfenced")
    with pytest.raises(ValueError, match="claim_token is required"):
        store.set_task_state(task["task_id"], "succeeded", result="unfenced", claim_token="")


def test_task_store_in_memory_database_persists_between_operations():
    store = TaskStore(":memory:")
    created = store.create_task(
        prompt="in-memory task", provider="local", model="test"
    )

    restored = store.get_task(created["task_id"])

    assert restored is not None
    assert restored["prompt"] == "in-memory task"
    assert restored["status"] == "queued"


def test_task_store_rejects_unbounded_or_invalid_list_limits(tmp_path):
    import pytest

    store = TaskStore(tmp_path / "task-list-limits.db")
    for limit in (0, -1, 501, True):
        with pytest.raises(ValueError, match="between 1 and 500"):
            store.list_tasks(limit)
