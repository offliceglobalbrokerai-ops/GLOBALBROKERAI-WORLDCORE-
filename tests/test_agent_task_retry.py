"""Bounded retry, backoff and stale-lease recovery tests."""
from worldcore.agent_store import AgentTaskStore


def test_failed_attempt_is_requeued_with_bounded_retry(tmp_path):
    store = AgentTaskStore(tmp_path / "retry.sqlite3")
    store.create_task("retry-a", "agent-03", "objective", max_attempts=2)
    first = store.claim_next()
    assert first["attempt_count"] == 1
    retried = store.fail_task(
        "retry-a", first["claim_token"], "TransientError",
        retry_base_seconds=0, retry_max_seconds=0,
    )
    assert retried["state"] == "queued"
    assert retried["attempt_count"] == 1
    second = store.claim_next()
    assert second["attempt_count"] == 2
    failed = store.fail_task("retry-a", second["claim_token"], "PermanentError")
    assert failed["state"] == "failed"
    assert failed["attempt_count"] == 2


def test_stale_lease_recovery_respects_attempt_limit(tmp_path):
    store = AgentTaskStore(tmp_path / "recovery.sqlite3")
    store.create_task("recover-a", "agent-03", "objective", max_attempts=1)
    claim = store.claim_next()
    with store._connection:
        store._connection.execute(
            "UPDATE omega_agent_tasks SET claimed_at='2000-01-01T00:00:00Z' WHERE task_id=?",
            ("recover-a",),
        )
    assert store.recover_stale_tasks(1) == 1
    task = store.get_task("recover-a")
    assert task["state"] == "failed"
    assert store.renew_lease("recover-a", "stale-token") is False

def test_worker_retries_transient_handler_failure(tmp_path):
    import asyncio
    from worldcore.agents import AgentFleet

    async def scenario():
        fleet = AgentFleet(
            database_path=str(tmp_path / "worker-retry.sqlite3"),
            retry_base_seconds=0,
            retry_max_seconds=0,
        )
        calls = 0

        async def handler(task, agent):
            nonlocal calls
            calls += 1
            if calls == 1:
                raise RuntimeError("temporary")
            return {"ok": True}

        fleet.register_handler("agent-03", handler)
        await fleet.submit("worker-retry", "agent-03", "objective")
        first = await fleet.run_one()
        assert first is not None
        assert first.state.value == "queued"
        second = await fleet.run_one()
        assert second is not None
        assert second.state.value == "succeeded"
        assert calls == 2

    asyncio.run(scenario())
