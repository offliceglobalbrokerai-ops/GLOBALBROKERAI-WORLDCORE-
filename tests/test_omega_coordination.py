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
        assert steps[0]["contract"]["agent_id"] == steps[0]["agent_id"]
        assert steps[0]["contract"]["deliverables"]
        assert steps[0]["contract"]["kernel_capabilities_granted"] == []
        assert steps[2]["contract"]["requires_operator_review"] is True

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
            current = omega.reconcile_agent_workflow(workflow_id)
            if index == 2:
                assert current["steps"][2]["state"] == "review_pending"
                omega.review_agent_workflow_step(
                    workflow_id, current["steps"][2]["step_id"],
                    "accepted", "Independent review verified", "test-operator",
                )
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


def test_independent_auditor_step_blocks_downstream_work_until_operator_accepts(tmp_path):
    async def scenario():
        omega = OmegaControlPlane(Kernel(tmp_path / "review-gate.sqlite3"))
        workflow = omega.create_agent_workflow("Review API integration and test the endpoint")
        workflow_id = workflow["workflow_id"]
        for agent_id in {step["agent_id"] for step in workflow["steps"]}:
            async def handler(task, agent):
                return {
                    "agent_id": agent.agent_id,
                    "text": "Independent findings and evidence",
                    "evidence": ["test-report-1"],
                }
            omega.agent_fleet.register_handler(agent_id, handler)

        await omega.dispatch_agent_workflow(workflow_id)
        for index in range(3):
            await omega.agent_fleet.run_pending()
            omega.reconcile_agent_workflow(workflow_id)
            if index < 2:
                await omega.dispatch_agent_workflow(workflow_id)

        pending = omega.get_agent_workflow(workflow_id)
        auditor_step = pending["steps"][2]
        assert auditor_step["state"] == "review_pending"
        assert pending["steps"][3]["state"] == "blocked"

        accepted = omega.review_agent_workflow_step(
            workflow_id, auditor_step["step_id"], "accepted",
            "Evidence and risk assessment verified", "operator-1",
        )
        assert accepted["steps"][2]["state"] == "succeeded"
        assert accepted["steps"][3]["state"] == "blocked"

        next_step = await omega.dispatch_agent_workflow(workflow_id)
        assert next_step["steps"][3]["state"] == "dispatched"
        reviews = omega.list_agent_reviews(auditor_step["task_id"])
        assert any(review["outcome"] == "accepted" for review in reviews)

    asyncio.run(scenario())


def test_independent_auditor_revision_request_pauses_and_requeues_with_feedback(tmp_path):
    async def scenario():
        omega = OmegaControlPlane(Kernel(tmp_path / "review-revision.sqlite3"))
        workflow = omega.create_agent_workflow("Review API integration")
        workflow_id = workflow["workflow_id"]
        for agent_id in {step["agent_id"] for step in workflow["steps"]}:
            async def handler(task, agent):
                return {"agent_id": agent.agent_id, "text": "Initial review"}
            omega.agent_fleet.register_handler(agent_id, handler)

        await omega.dispatch_agent_workflow(workflow_id)
        for index in range(3):
            await omega.agent_fleet.run_pending()
            omega.reconcile_agent_workflow(workflow_id)
            if index < 2:
                await omega.dispatch_agent_workflow(workflow_id)

        auditor = omega.get_agent_workflow(workflow_id)["steps"][2]
        paused = omega.review_agent_workflow_step(
            workflow_id, auditor["step_id"], "needs_revision",
            "The review omitted the migration rollback evidence", "operator-1",
        )
        assert paused["status"] == "paused_conflict"
        assert paused["steps"][2]["state"] == "blocked"
        assert paused["steps"][2]["error"] == "The review omitted the migration rollback evidence"

        conflict = paused["pause_conflict"]
        omega.resolve_context_conflict(
            conflict["conflict_id"], "Rollback evidence has been added to the review brief"
        )
        omega.resume_agent_workflow(workflow_id)
        redispatched = await omega.dispatch_agent_workflow(workflow_id)
        assert redispatched["steps"][2]["state"] == "dispatched"
        task = omega.agent_fleet.store.get_task(redispatched["steps"][2]["task_id"])
        assert "revision_feedback" in task["objective"]
        assert "rollback evidence" in task["objective"]

    asyncio.run(scenario())


def test_workflow_plan_steps_and_mission_contracts_persist_across_restart(tmp_path):
    database = tmp_path / "workflow-persistence.sqlite3"
    first = OmegaControlPlane(Kernel(database))
    created = first.create_agent_workflow("Review identity security and recovery")

    restored = OmegaControlPlane(Kernel(database))
    workflow = restored.get_agent_workflow(created["workflow_id"])
    assert workflow["status"] == "queued"
    assert len(workflow["steps"]) == 4
    assert workflow["steps"][0]["contract"]["contract_version"] == "1.0"
    assert workflow["steps"][2]["contract"]["requires_operator_review"] is True
