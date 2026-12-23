def test_fleet_status_does_not_expose_cross_tenant_task_identifiers(tmp_path):
    import asyncio

    from worldcore.agents import AgentFleet

    async def scenario():
        fleet = AgentFleet(database_path=str(tmp_path / "private-status.sqlite3"))
        await fleet.submit(
            "secret-task-id", "agent-03", "private objective",
            tenant_id="tenant-secret", owner_id="owner-secret",
        )
        status = fleet.status()
        serialized = str(status)
        assert "secret-task-id" not in serialized
        assert "tenant-secret" not in serialized
        assert "owner-secret" not in serialized
        assert status["queued_count"] == 1

    asyncio.run(scenario())


def test_fleet_rejects_non_finite_timeouts_and_retry_delays():
    import math
    import pytest

    from worldcore.agents import AgentFleet

    for value in (math.nan, math.inf, -math.inf):
        with pytest.raises(ValueError):
            AgentFleet(handler_timeout_seconds=value)
        with pytest.raises(ValueError):
            AgentFleet(retry_base_seconds=value)


def test_omega_status_does_not_expose_task_identifiers(tmp_path):
    import asyncio

    from fastapi.testclient import TestClient
    from worldcore.app import create_app

    async def scenario():
        client = TestClient(create_app(tmp_path / "omega-private-status.sqlite3"))
        response = client.post("/auth/register", json={
            "email": "status-owner@example.com",
            "display_name": "Status Owner",
            "password": "a-long-secure-password",
        })
        assert response.status_code == 201
        login = client.post("/auth/login", json={
            "email": "status-owner@example.com",
            "password": "a-long-secure-password",
        })
        token = login.json()["access_token"]
        created = client.post("/omega/agent-tasks", headers={
            "Authorization": f"Bearer {token}"
        }, json={
            "task_id": "omega-secret-task",
            "agent_id": "agent-03",
            "objective": "private",
        })
        assert created.status_code == 201
        report = client.get("/omega/status").json()
        assert "omega-secret-task" not in str(report)
        assert report["agent_fleet"]["queued_count"] == 1

    asyncio.run(scenario())
