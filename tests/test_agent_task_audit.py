"""Owner-scoped lifecycle audit log tests."""
from worldcore.agent_store import AgentTaskStore


def test_task_lifecycle_events_are_atomic_and_owner_scoped(tmp_path):
    store = AgentTaskStore(tmp_path / "task-events.sqlite3")
    store.create_task(
        "audited-task", "agent-03", "objective",
        tenant_id="tenant-a", owner_id="owner-a", max_attempts=2,
    )
    first = store.claim_next(max_running=2, max_running_per_tenant=2)
    assert first is not None
    store.fail_task(
        "audited-task", first["claim_token"], "TransientError",
        retry_base_seconds=0, retry_max_seconds=0,
    )
    second = store.claim_next(max_running=2, max_running_per_tenant=2)
    assert second is not None
    store.finish_task("audited-task", second["claim_token"], "succeeded", result={"ok": True})

    events = store.list_task_events(
        "audited-task", tenant_id="tenant-a", owner_id="owner-a"
    )
    assert [event["event_type"] for event in events] == [
        "succeeded", "claimed", "retry_scheduled", "claimed", "created"
    ]
    assert store.list_task_events(
        "audited-task", tenant_id="tenant-a", owner_id="other-owner"
    ) == []
