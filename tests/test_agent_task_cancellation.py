"""Owner-scoped cancellation and worker fencing for OMEGA tasks."""
import asyncio

from worldcore.agents import AgentFleet
from worldcore.agent_store import AgentTaskStore


def test_cancel_queued_task_is_terminal_and_owner_scoped(tmp_path):
    store = AgentTaskStore(tmp_path / "cancel-queued.sqlite3")
    store.create_task("task-a", "agent-03", "objective", tenant_id="t1", owner_id="u1")
    assert store.cancel_task("task-a", tenant_id="t2", owner_id="u1") is None
    cancelled = store.cancel_task("task-a", tenant_id="t1", owner_id="u1")
    assert cancelled["state"] == "cancelled"
    assert store.claim_next() is None


def test_running_cancellation_invalidates_claim_token(tmp_path):
    store = AgentTaskStore(tmp_path / "cancel-running.sqlite3")
    store.create_task("task-a", "agent-03", "objective", tenant_id="t1", owner_id="u1")
    claim = store.claim_next()
    cancelled = store.cancel_task("task-a", tenant_id="t1", owner_id="u1")
    assert cancelled["state"] == "cancelled"
    assert store.renew_lease("task-a", claim["claim_token"]) is False
    assert store.finish_task(
        "task-a", claim["claim_token"], "succeeded", result={"late": True}
    ) is None
    assert store.get_task("task-a")["state"] == "cancelled"


def test_worker_stops_handler_when_task_is_cancelled(tmp_path):
    async def scenario():
        fleet = AgentFleet(database_path=str(tmp_path / "cancel-worker.sqlite3"))
        started = asyncio.Event()
        stopped = asyncio.Event()

        async def handler(task, agent):
            started.set()
            try:
                await asyncio.Event().wait()
            finally:
                stopped.set()

        fleet.register_handler("agent-03", handler)
        await fleet.submit(
            "task-running", "agent-03", "long task",
            tenant_id="t1", owner_id="u1",
        )
        worker = asyncio.create_task(fleet.run_one())
        await asyncio.wait_for(started.wait(), timeout=2)
        cancelled = await fleet.cancel_task(
            "task-running", tenant_id="t1", owner_id="u1"
        )
        assert cancelled.state.value == "cancelled"
        await asyncio.wait_for(stopped.wait(), timeout=3)
        await asyncio.wait_for(worker, timeout=3)
        assert fleet.store.get_task("task-running")["state"] == "cancelled"

    asyncio.run(scenario())
