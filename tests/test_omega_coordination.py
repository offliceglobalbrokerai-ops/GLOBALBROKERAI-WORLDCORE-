"""Regression tests for OMEGA durable agent workflow coordination."""
import asyncio

import pytest
from fastapi.testclient import TestClient

from worldcore.app import create_app
from worldcore.kernel import Kernel
from worldcore.omega import OmegaControlPlane


def test_workflow_requires_approval_for_high_risk_objectives(tmp_path):
    omega = OmegaControlPlane(Kernel(tmp_path / "approval.sqlite3"))
    workflow = omega.create_agent_workflow("Delete database and deploy to production")

    assert workflow["status"] == "awaiting_approval"
    assert workflow["approval_required"] is True
    with pytest.raises(ValueError, match="cannot dispatch"):
        asyncio.run(omega.dispatch_agent_workflow(workflow["workflow_id"]))

    approved = omega.approve_agent_workflow(workflow["workflow_id"], "security-operator")
    assert approved["status"] == "queued"
    assert approved["approved_by"] == "security-operator"


def test_workflow_dispatches_steps_only_after_dependencies_succeed(tmp_path):
    async def scenario():
        omega = OmegaControlPlane(Kernel(tmp_path / "dependencies.sqlite3"))
        workflow = omega.create_agent_workflow("Review API integration and test the endpoint")
        workflow_id = workflow["workflow_id"]
        steps = workflow["steps"]
        assert steps[0]["state"] == "ready"
        assert steps[1]["state"] == "blocked"
        assert steps[1]["depends_on"] == ["step-1"]

        used_agents = {step["agent_id"] for step in steps}
        for agent_id in used_agents:
            async def handler(task, agent):
                return {
                    "agent_id": agent.agent_id,
                    "task_id": task.task_id,
                    "findings": "review completed",
                    "evidence": ["handler-result"],
                }
            omega.agent_fleet.register_handler(agent_id, handler)

        current = await omega.dispatch_agent_workflow(workflow_id)
        assert current["steps"][0]["state"] == "dispatched"
        assert current["steps"][1]["state"] == "blocked"

        for index in range(len(steps)):
            results = await omega.agent_fleet.run_pending()
            assert results
            omega.reconcile_agent_workflow(workflow_id)
            if index < len(steps) - 1:
                current = await omega.dispatch_agent_workflow(workflow_id)
                assert current["steps"][index + 1]["state"] == "dispatched"
                assert all(
                    step["state"] == "succeeded"
                    for step in current["steps"][:index + 1]
                )

        completed = omega.reconcile_agent_workflow(workflow_id)
        assert completed["status"] == "completed"
        assert all(step["state"] == "succeeded" for step in completed["steps"])

    asyncio.run(scenario())


def test_failed_workflow_step_can_be_retried_with_a_new_attempt(tmp_path):
    async def scenario():
        omega = OmegaControlPlane(Kernel(tmp_path / "retry.sqlite3"))
        workflow = omega.create_agent_workflow("Review the API")
        workflow_id = workflow["workflow_id"]
        await omega.dispatch_agent_workflow(workflow_id)

        failed = await omega.agent_fleet.run_pending()
        assert failed[0].state.value == "failed"
        omega.reconcile_agent_workflow(workflow_id)

        step = omega.get_agent_workflow(workflow_id)["steps"][0]
        retried = omega.retry_agent_workflow_step(workflow_id, step["step_id"])
        assert retried["steps"][0]["attempts"] == 2

        async def handler(task, agent):
            return {"verified": True, "agent_id": agent.agent_id}

        omega.agent_fleet.register_handler(step["agent_id"], handler)
        await omega.agent_fleet.run_pending()
        after = omega.reconcile_agent_workflow(workflow_id)
        assert after["steps"][0]["state"] == "succeeded"

    asyncio.run(scenario())


def test_conflict_pause_cancels_queued_task_and_requires_resolution(tmp_path):
    async def scenario():
        omega = OmegaControlPlane(Kernel(tmp_path / "pause.sqlite3"))
        workflow = omega.create_agent_workflow("Review a module integration")
        workflow_id = workflow["workflow_id"]
        dispatched = await omega.dispatch_agent_workflow(workflow_id)
        task_id = dispatched["steps"][0]["task_id"]

        paused = omega.pause_agent_workflow(workflow_id, "Dependency contract mismatch", "high")
        assert paused["status"] == "paused_conflict"
        assert omega.agent_fleet.store.get_task(task_id)["state"] == "cancelled"

        with pytest.raises(ValueError, match="Resolve the workflow conflict"):
            omega.resume_agent_workflow(workflow_id)

        conflict_id = paused["pause_conflict"]["conflict_id"]
        omega.resolve_context_conflict(conflict_id, "Dependency contract reconciled")
        resumed = omega.resume_agent_workflow(workflow_id)
        assert resumed["status"] == "queued"
        assert resumed["steps"][0]["state"] == "ready"

        redispatched = await omega.dispatch_agent_workflow(workflow_id)
        assert redispatched["steps"][0]["task_id"] != task_id
        assert redispatched["steps"][0]["attempts"] == 2

    asyncio.run(scenario())


def test_workflow_cancel_marks_pending_tasks_cancelled(tmp_path):
    async def scenario():
        omega = OmegaControlPlane(Kernel(tmp_path / "cancel.sqlite3"))
        workflow = omega.create_agent_workflow("Inspect storage recovery")
        dispatched = await omega.dispatch_agent_workflow(workflow["workflow_id"])
        task_id = dispatched["steps"][0]["task_id"]
        cancelled = omega.cancel_agent_workflow(workflow["workflow_id"])

        assert cancelled["status"] == "cancelled"
        assert omega.agent_fleet.store.get_task(task_id)["state"] == "cancelled"

    asyncio.run(scenario())


def test_workflow_api_creates_and_lists_coordinated_work(tmp_path, monkeypatch):
    monkeypatch.delenv("WORLDCORE_API_TOKEN", raising=False)
    monkeypatch.delenv("WORLDCORE_READ_TOKEN", raising=False)
    monkeypatch.delenv("WORLDCORE_AGENT_PROVIDER", raising=False)
    monkeypatch.delenv("WORLDCORE_AGENT_MODEL", raising=False)
    client = TestClient(create_app(tmp_path / "workflow-api.sqlite3"))

    created = client.post("/omega/workflows", json={
        "objective": "Review API integration and test the endpoint",
        "max_attempts": 2,
    })
    assert created.status_code == 201
    workflow = created.json()
    assert workflow["status"] == "queued"
    assert len(workflow["steps"]) == 4
    assert workflow["steps"][1]["depends_on"] == ["step-1"]

    listed = client.get("/omega/workflows")
    assert listed.status_code == 200
    assert listed.json()["workflows"][0]["workflow_id"] == workflow["workflow_id"]
    assert client.get("/omega/agents").json()["agents"]
    assert client.post("/omega/agents/run").status_code == 409
