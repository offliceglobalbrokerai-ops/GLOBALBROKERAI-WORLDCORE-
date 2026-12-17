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
