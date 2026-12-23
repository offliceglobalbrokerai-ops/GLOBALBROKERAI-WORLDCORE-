"""Durable scheduler quotas and tenant fairness tests."""
from worldcore.agent_store import AgentTaskStore


def test_scheduler_enforces_global_and_per_tenant_running_caps(tmp_path):
    store = AgentTaskStore(tmp_path / "scheduler.sqlite3")
    store.create_task("a-1", "agent-03", "A1", tenant_id="tenant-a", owner_id="owner-a")
    store.create_task("a-2", "agent-03", "A2", tenant_id="tenant-a", owner_id="owner-a")
    store.create_task("b-1", "agent-03", "B1", tenant_id="tenant-b", owner_id="owner-b")
    store.create_task("c-1", "agent-03", "C1", tenant_id="tenant-c", owner_id="owner-c")

    first = store.claim_next(max_running=2, max_running_per_tenant=1)
    second = store.claim_next(max_running=2, max_running_per_tenant=1)
    third = store.claim_next(max_running=2, max_running_per_tenant=1)

    assert first is not None
    assert second is not None
    assert first["tenant_id"] == "tenant-a"
    assert second["tenant_id"] == "tenant-b"
    assert third is None


def test_scheduler_allows_next_tenant_after_capacity_is_released(tmp_path):
    store = AgentTaskStore(tmp_path / "scheduler-release.sqlite3")
    store.create_task("a-1", "agent-03", "A1", tenant_id="tenant-a", owner_id="owner-a")
    store.create_task("a-2", "agent-03", "A2", tenant_id="tenant-a", owner_id="owner-a")
    first = store.claim_next(max_running=1, max_running_per_tenant=1)
    assert first is not None
    assert store.claim_next(max_running=1, max_running_per_tenant=1) is None

    store.finish_task("a-1", first["claim_token"], "succeeded", result={"ok": True})
    second = store.claim_next(max_running=1, max_running_per_tenant=1)
    assert second is not None
    assert second["task_id"] == "a-2"


def test_scheduler_rejects_invalid_capacity_values(tmp_path):
    store = AgentTaskStore(tmp_path / "scheduler-invalid.sqlite3")
    for kwargs in (
        {"max_running": 0, "max_running_per_tenant": 1},
        {"max_running": 1, "max_running_per_tenant": 0},
    ):
        try:
            store.claim_next(**kwargs)
        except ValueError:
            pass
        else:
            raise AssertionError("invalid scheduler capacity must be rejected")


def test_global_running_cap_is_shared_across_store_connections(tmp_path):
    database = tmp_path / "shared-queue.sqlite3"
    first_store = AgentTaskStore(database)
    second_store = AgentTaskStore(database)
    first_store.create_task("shared-a", "agent-03", "A", tenant_id="tenant-a")
    second_store.create_task("shared-b", "agent-03", "B", tenant_id="tenant-b")

    first = first_store.claim_next(max_running=1, max_running_per_tenant=1)
    second = second_store.claim_next(max_running=1, max_running_per_tenant=1)

    assert first is not None
    assert second is None


def test_tenant_queue_cap_prevents_one_tenant_starving_global_queue(tmp_path, monkeypatch):
    import pytest
    import worldcore.agent_store as agent_store_module

    monkeypatch.setattr(agent_store_module, "_MAX_QUEUED_TASKS_PER_TENANT", 1)
    store = AgentTaskStore(tmp_path / "tenant-queue-cap.sqlite3")
    store.create_task("tenant-a-task", "agent-03", "A", tenant_id="tenant-a")
    with pytest.raises(ValueError, match="tenant agent task queue is full"):
        store.create_task("tenant-a-overflow", "agent-03", "A2", tenant_id="tenant-a")

    other = store.create_task(
        "tenant-b-task", "agent-03", "B", tenant_id="tenant-b"
    )
    assert other["tenant_id"] == "tenant-b"


def test_store_rejects_boolean_retry_attempt_limit(tmp_path):
    import pytest

    store = AgentTaskStore(tmp_path / "invalid-attempts.sqlite3")
    with pytest.raises(ValueError, match="max_attempts"):
        store.create_task(
            "boolean-attempts", "agent-03", "invalid",
            tenant_id="tenant-a", owner_id="owner-a", max_attempts=True,
        )
