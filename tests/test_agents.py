"""Tests for the declarative 40-agent fleet and bounded dispatcher."""

import asyncio

import pytest

from worldcore.agents import AgentFleet, TaskState, list_agents


def test_registry_contains_forty_unique_agents_and_omega_authority():
    agents = list_agents()
    assert len(agents) == 40
    assert len({agent["agent_id"] for agent in agents}) == 40
    assert agents[0]["agent_id"] == "agent-01"
    assert agents[0]["reports_to"] == "omega"
    assert agents[-1]["agent_id"] == "agent-40"
    assert agents[-1]["reports_to"] == "omega"


def test_task_dispatch_requires_explicit_handler_and_records_result():
    async def scenario():
        fleet = AgentFleet(max_concurrency=2)
        queued = await fleet.submit("task-1", "agent-15", "Run regression suite")
        assert queued.state is TaskState.QUEUED

        failed = await fleet.run_one()
        assert failed.state is TaskState.FAILED
        assert "No runtime handler" in failed.error

        async def handler(task, agent):
            return {"agent": agent.agent_id, "objective": task.objective}

        fleet.register_handler("agent-15", handler)
        await fleet.submit("task-2", "agent-15", "Inspect test report")
        completed = await fleet.run_one()
        assert completed.state is TaskState.SUCCEEDED
        assert completed.result["agent"] == "agent-15"

    asyncio.run(scenario())


def test_dispatcher_rejects_duplicate_or_invalid_tasks():
    async def scenario():
        fleet = AgentFleet()
        await fleet.submit("same", "agent-01", "Coordinate")
        with pytest.raises(ValueError, match="unique"):
            await fleet.submit("same", "agent-01", "Duplicate")
        with pytest.raises(KeyError, match="unknown agent"):
            await fleet.submit("unknown", "agent-99", "Invalid")
        with pytest.raises(ValueError, match="objective"):
            await fleet.submit("empty", "agent-01", "  ")

    asyncio.run(scenario())


def test_dispatcher_rejects_invalid_concurrency_and_unknown_handlers():
    with pytest.raises(ValueError, match="positive integer"):
        AgentFleet(max_concurrency=0)
    fleet = AgentFleet()
    with pytest.raises(KeyError, match="unknown agent"):
        fleet.register_handler("agent-99", lambda *_: None)


def test_agent_tasks_persist_across_fleet_restarts(tmp_path):
    database = tmp_path / "agent-fleet.sqlite3"

    async def scenario():
        fleet = AgentFleet(database_path=str(database))
        await fleet.submit(
            "durable-1", "agent-15", "Run regression suite",
            actor_id="operator-1", tenant_id="tenant-1",
        )
        assert fleet.get_task("durable-1").state is TaskState.QUEUED

        restored = AgentFleet(database_path=str(database))
        task = restored.get_task("durable-1")
        assert task.state is TaskState.QUEUED
        status = restored.status()
        assert status["queued_count"] == 1
        assert status["tasks"][0]["actor_id"] == "operator-1"
        assert status["tasks"][0]["tenant_id"] == "tenant-1"

    asyncio.run(scenario())


def test_running_agent_task_is_not_replayed_or_invalidated_by_second_process(tmp_path):
    import sqlite3

    database = tmp_path / "agent-interrupted.sqlite3"

    async def scenario():
        fleet = AgentFleet(database_path=str(database))
        await fleet.submit("interrupted-1", "agent-15", "Run tests")
        with sqlite3.connect(database) as connection:
            connection.execute(
                "UPDATE omega_agent_tasks SET state='running', lease_token='stale' "
                "WHERE task_id='interrupted-1'"
            )

        # A second process cannot safely conclude that the first process died.
        # Keep the lease visible and do not put the task back in the queue.
        restored = AgentFleet(database_path=str(database))
        task = restored.get_task("interrupted-1")
        assert task.state is TaskState.RUNNING
        assert restored.status()["queued_count"] == 0
        assert restored.status()["running_count"] == 1

    asyncio.run(scenario())


def test_agent_task_queue_cancellation_and_durable_result(tmp_path):
    database = tmp_path / "agent-cancel.sqlite3"

    async def scenario():
        fleet = AgentFleet(max_concurrency=2, database_path=str(database))
        await fleet.submit("cancel-1", "agent-15", "Do not run")
        assert fleet.cancel("cancel-1") is True
        assert fleet.get_task("cancel-1").state is TaskState.CANCELLED
        assert fleet.cancel("cancel-1") is False

        async def handler(task, agent):
            return {"agent_id": agent.agent_id, "task_id": task.task_id}

        fleet.register_handler("agent-15", handler)
        await fleet.submit("success-1", "agent-15", "Run safely")
        completed = await fleet.run_one()
        assert completed.state is TaskState.SUCCEEDED
        restored = AgentFleet(database_path=str(database))
        assert restored.get_task("success-1").result == {
            "agent_id": "agent-15", "task_id": "success-1"
        }

    asyncio.run(scenario())


def test_agent_fleet_enforces_concurrency_across_worker_instances(tmp_path):
    database = tmp_path / "agent-global-concurrency.sqlite3"

    async def scenario():
        first = AgentFleet(max_concurrency=1, database_path=str(database))
        second = AgentFleet(max_concurrency=1, database_path=str(database))
        await first.submit("running-1", "agent-15", "Already leased")
        await second.submit("queued-2", "agent-15", "Must wait")

        # Simulate a live lease owned by another worker process.
        import sqlite3
        with sqlite3.connect(database) as connection:
            connection.execute(
                "UPDATE omega_agent_tasks SET state='running', lease_token='active-lease' "
                "WHERE task_id='running-1'"
            )

        assert await second.run_one() is None
        assert second.get_task("queued-2").state is TaskState.QUEUED

    asyncio.run(scenario())


def test_task_details_and_cancellation_are_scoped_to_submitting_actor(tmp_path):
    database = tmp_path / "agent-actor-scope.sqlite3"

    async def scenario():
        fleet = AgentFleet(database_path=str(database))
        await fleet.submit(
            "private-task", "agent-15", "Private objective",
            actor_id="account-a",
        )

        assert fleet.get_task_for_actor("private-task", "account-a")["objective"] == "Private objective"
        assert fleet.get_task_for_actor("private-task", "account-b") is None
        assert fleet.cancel_for_actor("private-task", "account-b") is None
        assert fleet.get_task("private-task").state is TaskState.QUEUED

        assert fleet.cancel_for_actor("private-task", "account-a") is True
        assert fleet.get_task_for_actor("private-task", "account-a")["state"] == "cancelled"
        assert fleet.cancel_for_actor("private-task", "account-a") is False

    asyncio.run(scenario())
