import sqlite3
import time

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


def test_claim_and_completion_require_current_lease(tmp_path) -> None:
    store = TaskStore(tmp_path / "tasks.db")
    task = store.create_task(prompt="hello", provider="ollama", model="qwen")
    claimed = store.claim_task(task["task_id"])
    assert claimed is not None
    assert claimed["status"] == "running"
    assert claimed["attempt_count"] == 1
    assert claimed["lease_token"]

    assert store.set_task_state(
        task["task_id"], "succeeded", result="forged"
    ) is None
    finished = store.set_task_state(
        task["task_id"], "succeeded", result="hello world",
        lease_token=claimed["lease_token"],
    )
    assert finished is not None
    assert finished["result"] == "hello world"
    assert finished["lease_token"] is None
    assert store.set_task_state(
        task["task_id"], "failed", error="late",
        lease_token=claimed["lease_token"],
    ) is None


def test_task_state_cannot_skip_running_or_reopen_terminal_task(tmp_path):
    store = TaskStore(tmp_path / "tasks.db")
    task = store.create_task(prompt="hello", provider="ollama", model="qwen")
    with pytest.raises(ValueError):
        store.set_task_state(task["task_id"], "succeeded", result="skipped")
    claimed = store.claim_task(task["task_id"])
    assert claimed is not None
    finished = store.set_task_state(
        task["task_id"], "succeeded", result="ok",
        lease_token=claimed["lease_token"],
    )
    assert finished is not None
    assert store.claim_task(task["task_id"]) is None


def test_expired_lease_can_be_reclaimed_but_old_token_cannot_complete(tmp_path):
    store = TaskStore(tmp_path / "lease.db")
    task = store.create_task(prompt="work", provider="local", model="test")
    first = store.claim_task(task["task_id"], lease_seconds=1)
    assert first is not None
    time.sleep(1.05)

    second = store.claim_task(task["task_id"], lease_seconds=10)
    assert second is not None
    assert second["lease_token"] != first["lease_token"]
    assert second["attempt_count"] == 2
    assert store.set_task_state(
        task["task_id"], "succeeded", result="stale",
        lease_token=first["lease_token"],
    ) is None
    assert store.set_task_state(
        task["task_id"], "succeeded", result="fresh",
        lease_token=second["lease_token"],
    )["result"] == "fresh"


def test_expired_lease_attempt_budget_becomes_terminal(tmp_path):
    store = TaskStore(tmp_path / "exhaustion.db")
    task = store.create_task(prompt="work", provider="local", model="test")
    first = store.claim_task(task["task_id"], lease_seconds=1, max_attempts=2)
    assert first is not None
    time.sleep(1.05)
    second = store.claim_task(task["task_id"], lease_seconds=1, max_attempts=2)
    assert second is not None
    time.sleep(1.05)

    assert store.claim_task(task["task_id"], max_attempts=2) is None
    failed = store.get_task(task["task_id"])
    assert failed is not None
    assert failed["status"] == "failed"
    assert failed["error"] == "LeaseExpiredMaxAttempts"


def test_heartbeat_extends_only_current_unexpired_lease(tmp_path):
    store = TaskStore(tmp_path / "heartbeat.db")
    task = store.create_task(prompt="work", provider="local", model="test")
    claim = store.claim_task(task["task_id"], lease_seconds=1)
    assert claim is not None
    assert store.heartbeat_task(
        task["task_id"], claim["lease_token"], lease_seconds=10
    )
    assert not store.heartbeat_task(
        task["task_id"], "not-the-token", lease_seconds=10
    )


def test_local_free_core_scope_cannot_read_claim_or_complete_tenant_tasks(tmp_path):
    store = TaskStore(tmp_path / "scoped-tasks.db")
    local = store.create_task(prompt="local", provider="local", model="test")
    tenant = store.create_task(
        prompt="private tenant", provider="local", model="test", tenant_id="org-a"
    )

    assert [row["task_id"] for row in store.list_tasks()] == [local["task_id"]]
    assert store.get_task(tenant["task_id"]) is None
    assert store.claim_task(tenant["task_id"]) is None

    claimed = store.claim_task(tenant["task_id"], tenant_id="org-a")
    assert claimed is not None
    assert claimed["tenant_id"] == "org-a"
    assert store.set_task_state(
        tenant["task_id"], "succeeded", result="wrong-scope",
        lease_token=claimed["lease_token"],
    ) is None
    completed = store.set_task_state(
        tenant["task_id"], "succeeded", result="tenant-result",
        tenant_id="org-a", lease_token=claimed["lease_token"],
    )
    assert completed is not None
    assert completed["result"] == "tenant-result"


def test_priority_orders_claims_and_records_events(tmp_path):
    store = TaskStore(tmp_path / "priority.db")
    low = store.create_task(
        prompt="low", provider="local", model="test", priority=0
    )
    high = store.create_task(
        prompt="high", provider="local", model="test", priority=10
    )
    claimed = store.claim_task()
    assert claimed is not None
    assert claimed["task_id"] == high["task_id"]
    events = store.task_events(high["task_id"])
    assert [event["event_type"] for event in events] == ["created", "claimed"]
    assert store.claim_task()["task_id"] == low["task_id"]


def test_legacy_schema_is_migrated_without_losing_rows(tmp_path):
    path = tmp_path / "legacy.db"
    with sqlite3.connect(path) as connection:
        connection.execute(
            """CREATE TABLE tasks (
                task_id TEXT PRIMARY KEY, prompt TEXT NOT NULL, provider TEXT NOT NULL,
                model TEXT NOT NULL,
                status TEXT NOT NULL CHECK(status IN ('queued','running','succeeded','failed')),
                result TEXT, error TEXT,
                created_at TEXT NOT NULL DEFAULT '2026-01-01T00:00:00Z',
                updated_at TEXT NOT NULL DEFAULT '2026-01-01T00:00:00Z',
                tenant_id TEXT
            )"""
        )
        connection.execute(
            "INSERT INTO tasks(task_id,prompt,provider,model,status) "
            "VALUES ('legacy','kept','local','test','queued')"
        )
    store = TaskStore(path)
    row = store.get_task("legacy")
    assert row is not None
    assert row["prompt"] == "kept"
    assert row["attempt_count"] == 0
    assert row["lease_token"] is None


def test_input_limits_are_validated(tmp_path):
    store = TaskStore(tmp_path / "validation.db")
    with pytest.raises(ValueError):
        store.create_task(prompt=" ", provider="local", model="test")
    with pytest.raises(ValueError):
        store.create_task(prompt="ok", provider="local", model="test", priority=1001)
    with pytest.raises(ValueError):
        store.list_tasks(limit=0)
    with pytest.raises(ValueError):
        store.claim_task(lease_seconds=float("inf"))
    with pytest.raises(ValueError):
        store.get_task("x", tenant_id=" ")
