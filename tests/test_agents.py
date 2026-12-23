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
