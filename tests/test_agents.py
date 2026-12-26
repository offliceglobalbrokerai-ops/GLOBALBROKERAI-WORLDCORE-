"""Tests for the declarative 40-agent fleet and bounded dispatcher."""

import asyncio
import sqlite3

import pytest

from worldcore.agents import AgentFleet, TaskState, list_agents
from worldcore.agent_store import AgentTaskStore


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


def test_agent_tasks_persist_across_fleet_restart_and_resume(tmp_path):
    async def scenario():
        database = tmp_path / "agent-tasks.sqlite3"
        first = AgentFleet(database_path=str(database))
        await first.submit("durable-1", "agent-15", "Verify full test suite")

        restored = AgentFleet(database_path=str(database))
        assert restored.status()["queued_count"] == 1

        async def handler(task, agent):
            return {"task": task.task_id, "agent": agent.agent_id}

        restored.register_handler("agent-15", handler)
        completed = await restored.run_one()
        assert completed.state is TaskState.SUCCEEDED
        assert completed.result == {"task": "durable-1", "agent": "agent-15"}

        restarted_again = AgentFleet(database_path=str(database))
        assert restarted_again.status()["queued_count"] == 0
        assert restarted_again.status()["task_count"] == 1
        assert restarted_again.store.list_tasks(10)[0]["result"] == {
            "task": "durable-1", "agent": "agent-15"
        }

    asyncio.run(scenario())


def test_agent_fleet_recovers_expired_claims_and_fences_old_workers(tmp_path):
    from worldcore.agent_store import AgentTaskStore

    database = tmp_path / "agent-recovery.sqlite3"
    store = AgentTaskStore(database)
    store.create_task("recover-1", "agent-03", "Recover data")
    first = store.claim_next()
    old_token = first["claim_token"]
    with store._lock, store._connection:
        store._connection.execute(
            "UPDATE omega_agent_tasks SET claimed_at='2000-01-01T00:00:00.000Z' "
            "WHERE task_id='recover-1'"
        )
    assert store.recover_stale_tasks(60) == 1
    second = store.claim_next()
    assert second["claim_token"] != old_token
    assert store.finish_task("recover-1", old_token, "succeeded", result={"stale": True}) is None
    finished = store.finish_task(
        "recover-1", second["claim_token"], "succeeded", result={"fresh": True}
    )
    assert finished["result"] == {"fresh": True}


def test_agent_fleet_status_does_not_expose_task_objectives_or_results(tmp_path):
    async def scenario():
        fleet = AgentFleet(database_path=str(tmp_path / "agent-status.sqlite3"))
        await fleet.submit("private-1", "agent-05", "private objective text")
        status = fleet.status()
        assert status["tasks"][0]["task_id"] == "private-1"
        assert "objective" not in status["tasks"][0]
        assert "result" not in status["tasks"][0]

    asyncio.run(scenario())


def test_agent_handlers_must_be_async_callables():
    fleet = AgentFleet()
    with pytest.raises(TypeError, match="async callable"):
        fleet.register_handler("agent-15", lambda task, agent: {"done": True})


def test_agent_task_store_bounds_queue_and_result_payloads(tmp_path, monkeypatch):
    from worldcore import agent_store

    store = agent_store.AgentTaskStore(tmp_path / "agent-bounds.sqlite3")
    monkeypatch.setattr(agent_store, "_MAX_QUEUED_TASKS", 1)
    store.create_task("bounded-1", "agent-03", "First")
    with pytest.raises(ValueError, match="queue is full"):
        store.create_task("bounded-2", "agent-03", "Second")

    claim = store.claim_next()
    with pytest.raises(ValueError, match="exceeds 1 MiB"):
        store.finish_task(
            "bounded-1", claim["claim_token"], "succeeded",
            result={"payload": "x" * (1024 * 1024)},
        )


def test_agent_task_store_migrates_legacy_schema_and_fences_cancellation(tmp_path):
    from worldcore.agent_store import AgentTaskStore

    database = tmp_path / "legacy-agent-tasks.sqlite3"
    connection = sqlite3.connect(database)
    connection.execute("""CREATE TABLE omega_agent_tasks (
        task_id TEXT PRIMARY KEY, agent_id TEXT NOT NULL, objective TEXT NOT NULL,
        state TEXT NOT NULL CHECK(state IN ('queued', 'running', 'succeeded', 'failed')),
        result TEXT, error TEXT,
        created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
        updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
        claimed_at TEXT, claim_token TEXT
    )""")
    connection.execute(
        "INSERT INTO omega_agent_tasks(task_id,agent_id,objective,state) VALUES ('legacy-1','agent-03','Legacy work','queued')"
    )
    connection.commit()
    connection.close()

    store = AgentTaskStore(database)
    migrated = store.get_task("legacy-1")
    assert migrated["state"] == "queued"
    assert migrated["attempt_count"] == 0
    assert migrated["cancel_requested"] is False
    assert store.request_cancel("legacy-1")["state"] == "cancelled"

    store.create_task("running-1", "agent-03", "Running work")
    claim = store.claim_next()
    assert claim["task_id"] == "running-1"
    store.request_cancel("running-1")
    finished = store.finish_task(
        "running-1", claim["claim_token"], "succeeded", result={"should_not_publish": True}
    )
    assert finished["state"] == "cancelled"
    assert finished["result"] is None


def test_agent_registry_status_exposes_runtime_handler_readiness_without_secrets():
    fleet = AgentFleet()
    async def handler(task, agent):
        return {"ok": True}
    fleet.register_handler("agent-15", handler)
    status = fleet.status()
    assert len(status["agents"]) == 40
    quality = next(item for item in status["agents"] if item["agent_id"] == "agent-15")
    coordinator = next(item for item in status["agents"] if item["agent_id"] == "agent-01")
    assert quality["handler_configured"] is True
    assert coordinator["handler_configured"] is False
    assert quality["reports_to"] == "agent-01"
    assert all("handler" not in item or isinstance(item["handler"], bool) for item in status["agents"])


def test_agent_task_queue_is_tenant_scoped(tmp_path):
    async def scenario():
        fleet = AgentFleet(
            max_concurrency=1,
            database_path=tmp_path / "tenant-agent-tasks.db",
        )

        async def handler(task, agent):
            return {
                "task_id": task.task_id,
                "tenant_id": task.tenant_id,
                "agent_id": agent.agent_id,
            }

        fleet.register_handler("agent-15", handler)
        await fleet.submit(
            "tenant-a-task", "agent-15", "Tenant A work", tenant_id="tenant-A"
        )
        await fleet.submit(
            "tenant-b-task", "agent-15", "Tenant B work", tenant_id="tenant-B"
        )

        assert fleet.store.get_task(
            "tenant-a-task", tenant_id="tenant-B"
        ) is None
        assert [item["task_id"] for item in fleet.store.list_tasks(
            tenant_id="tenant-A"
        )] == ["tenant-a-task"]

        completed = await fleet.run_one(tenant_id="tenant-A")
        assert completed.state is TaskState.SUCCEEDED
        assert completed.tenant_id == "tenant-A"
        assert completed.result["tenant_id"] == "tenant-A"
        assert fleet.store.get_task(
            "tenant-b-task", tenant_id="tenant-B"
        )["state"] == "queued"
        assert fleet.status(tenant_id="tenant-A")["task_count"] == 1
        assert fleet.status(tenant_id="tenant-B")["task_count"] == 1
        fleet.store.close()

    asyncio.run(scenario())


def test_agent_task_store_migrates_legacy_tasks_to_system_tenant(tmp_path):
    path = tmp_path / "legacy-agent-tasks.db"
    with sqlite3.connect(path) as connection:
        connection.execute("""
            CREATE TABLE omega_agent_tasks (
                task_id TEXT PRIMARY KEY,
                agent_id TEXT NOT NULL,
                objective TEXT NOT NULL,
                state TEXT NOT NULL CHECK(state IN ('queued','running','succeeded','failed')),
                result TEXT,
                error TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                claimed_at TEXT,
                claim_token TEXT
            )
        """)
        connection.execute(
            """INSERT INTO omega_agent_tasks
               (task_id, agent_id, objective, state, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (
                "legacy-task", "agent-15", "legacy objective", "queued",
                "2026-12-25T00:00:00Z", "2026-12-25T00:00:00Z",
            ),
        )

    store = AgentTaskStore(path)
    task = store.get_task("legacy-task", tenant_id="system")
    assert task is not None
    assert task["tenant_id"] == "system"
    assert task["state"] == "queued"
    assert task["attempt_count"] == 0
    assert task["cancel_requested"] == 0
    store.close()
