"""Worker-pool scheduling integration tests."""
import asyncio

from worldcore.agents import AgentFleet


def test_run_pending_drains_queue_without_exceeding_tenant_quota(tmp_path):
    async def scenario():
        fleet = AgentFleet(
            max_concurrency=4,
            max_running_per_tenant=2,
            database_path=str(tmp_path / "fleet-scheduler.sqlite3"),
        )
        active = 0
        peak = 0
        completed = 0

        async def handler(task, agent):
            nonlocal active, peak, completed
            active += 1
            peak = max(peak, active)
            await asyncio.sleep(0.01)
            active -= 1
            completed += 1
            return {"task": task.task_id}

        fleet.register_handler("agent-03", handler)
        for index in range(7):
            await fleet.submit(
                f"task-{index}", "agent-03", "objective",
                tenant_id="one-tenant", owner_id="owner",
            )

        results = await fleet.run_pending()
        assert len(results) == 7
        assert completed == 7
        assert peak == 2
        assert fleet.store.count_queued() == 0
        assert fleet.store.counts_by_state()["succeeded"] == 7

    asyncio.run(scenario())
