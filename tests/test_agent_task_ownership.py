"""Tenant and owner isolation tests for durable OMEGA agent tasks."""

import asyncio

from worldcore.agents import AgentFleet
from worldcore.agent_store import AgentTaskStore


def test_agent_task_store_scopes_reads_by_tenant_and_owner(tmp_path):
    store = AgentTaskStore(tmp_path / "ownership.sqlite3")
    store.create_task(
        "task-a", "agent-03", "Tenant A private task",
        tenant_id="tenant-a", owner_id="user-a",
    )
    store.create_task(
        "task-b", "agent-03", "Tenant B private task",
        tenant_id="tenant-b", owner_id="user-b",
    )

    assert store.get_task("task-a", tenant_id="tenant-b") is None
    assert store.get_task("task-a", tenant_id="tenant-a", owner_id="user-b") is None
    assert store.get_task(
        "task-a", tenant_id="tenant-a", owner_id="user-a"
    )["objective"] == "Tenant A private task"
    assert [row["task_id"] for row in store.list_tasks(
        tenant_id="tenant-a", owner_id="user-a"
    )] == ["task-a"]


def test_agent_fleet_persists_task_owner_and_tenant(tmp_path):
    async def scenario():
        fleet = AgentFleet(database_path=str(tmp_path / "fleet-ownership.sqlite3"))
        task = await fleet.submit(
            "owned-task", "agent-03", "Scoped objective",
            tenant_id="org-42", owner_id="user-7",
        )
        assert task.tenant_id == "org-42"
        assert task.owner_id == "user-7"
        stored = fleet.store.get_task(
            "owned-task", tenant_id="org-42", owner_id="user-7"
        )
        assert stored is not None
        assert stored["tenant_id"] == "org-42"
        assert stored["owner_id"] == "user-7"
        assert fleet.store.get_task("owned-task", tenant_id="org-other") is None

    asyncio.run(scenario())


def test_existing_task_database_migrates_owner_columns_without_data_loss(tmp_path):
    import sqlite3

    database = tmp_path / "legacy-agent-tasks.sqlite3"
    connection = sqlite3.connect(database)
    connection.execute(
        """CREATE TABLE omega_agent_tasks (
            task_id TEXT PRIMARY KEY, agent_id TEXT NOT NULL,
            objective TEXT NOT NULL,
            state TEXT NOT NULL CHECK(state IN ('queued','running','succeeded','failed')),
            result TEXT, error TEXT,
            created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
            updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
            claimed_at TEXT, claim_token TEXT
        )"""
    )
    connection.execute(
        "INSERT INTO omega_agent_tasks(task_id,agent_id,objective,state) VALUES "
        "('legacy-1','agent-03','Legacy objective','queued')"
    )
    connection.commit()
    connection.close()

    store = AgentTaskStore(database)
    migrated = store.get_task("legacy-1", tenant_id="default", owner_id="system")
    assert migrated is not None
    assert migrated["objective"] == "Legacy objective"
    assert migrated["tenant_id"] == "default"
    assert migrated["owner_id"] == "system"



def test_schema_rebuild_preserves_existing_retry_metadata(tmp_path):
    import sqlite3

    database = tmp_path / "intermediate-agent-tasks.sqlite3"
    connection = sqlite3.connect(database)
    connection.execute(
        """CREATE TABLE omega_agent_tasks (
            task_id TEXT PRIMARY KEY, agent_id TEXT NOT NULL,
            objective TEXT NOT NULL,
            state TEXT NOT NULL CHECK(state IN ('queued','running','succeeded','failed')),
            result TEXT, error TEXT,
            created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
            updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
            claimed_at TEXT, claim_token TEXT,
            attempt_count INTEGER NOT NULL DEFAULT 0,
            max_attempts INTEGER NOT NULL DEFAULT 3,
            next_run_at TEXT
        )"""
    )
    connection.execute(
        """INSERT INTO omega_agent_tasks(
            task_id, agent_id, objective, state, attempt_count, max_attempts, next_run_at
        ) VALUES ('retry-legacy', 'agent-03', 'preserve retry', 'queued', 2, 5,
                  '2099-01-01T00:00:00.000Z')"""
    )
    connection.commit()
    connection.close()

    store = AgentTaskStore(database)
    migrated = store.get_task("retry-legacy")
    assert migrated is not None
    assert migrated["attempt_count"] == 2
    assert migrated["max_attempts"] == 5
    assert migrated["next_run_at"] == "2099-01-01T00:00:00.000Z"


def test_task_ids_are_normalized_and_duplicate_ids_return_validation_error(tmp_path):
    import pytest

    store = AgentTaskStore(tmp_path / "duplicate-task-id.sqlite3")
    created = store.create_task(
        "  normalized-task  ", "  agent-03  ", "objective",
        tenant_id="tenant-a", owner_id="owner-a",
    )
    assert created["task_id"] == "normalized-task"
    assert created["agent_id"] == "agent-03"
    with pytest.raises(ValueError, match="task_id already exists"):
        store.create_task(
            "normalized-task", "agent-03", "another objective",
            tenant_id="tenant-b", owner_id="owner-b",
        )


def test_task_event_limit_rejects_boolean(tmp_path):
    import pytest

    store = AgentTaskStore(tmp_path / "event-limit.sqlite3")
    store.create_task("event-limit-task", "agent-03", "objective")
    with pytest.raises(ValueError, match="limit"):
        store.list_task_events(
            "event-limit-task", tenant_id="default", owner_id="system", limit=True
        )
