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


def test_task_store_applies_versioned_migrations_idempotently(tmp_path):
    import sqlite3
    from worldcore.database import TaskStore
    from worldcore.schema_migrations import run_migrations

    path = tmp_path / "schema-migrations.sqlite3"
    with sqlite3.connect(path) as db:
        db.execute(
            "CREATE TABLE tasks (task_id TEXT PRIMARY KEY, prompt TEXT NOT NULL, "
            "provider TEXT NOT NULL, model TEXT NOT NULL, status TEXT NOT NULL, "
            "created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')))"
        )
    store = TaskStore(path)
    assert run_migrations(path) == []
    with sqlite3.connect(path) as db:
        columns = {row[1] for row in db.execute("PRAGMA table_info(tasks)")}
        applied = db.execute(
            "SELECT version FROM worldcore_schema_migrations ORDER BY version"
        ).fetchall()
    assert {"result", "error", "updated_at", "tenant_id", "owner_id"} <= columns
    assert applied == [(1,)]
    assert store.create_task(
        prompt="migration", provider="local", model="test", owner_id="user-1"
    )["owner_id"] == "user-1"
