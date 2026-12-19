from dataclasses import dataclass

import pytest

from worldcore.ai.orchestrator import AIOrchestrator
from worldcore.ai.providers import ProviderResponse
from worldcore.ai.workflow_executor import AIWorkflowExecutor
from worldcore.workflow_engine import WorkflowStore


@dataclass
class FakeProvider:
    name: str = "fake"

    def generate(self, prompt: str, *, model: str, timeout: float = 60.0) -> ProviderResponse:
        assert "workflow_input" in prompt
        return ProviderResponse(text="AI step completed", provider=self.name, model=model)


def _run(store: WorkflowStore, capability: str = "ai.generate", approval: bool = False):
    definition = store.create_definition(
        tenant_id="tenant-a", actor_id="admin",
        name="AI workflow",
        steps=[{
            "key": "analyze", "title": "Analyze supplied record",
            "required_capability": capability,
            "approval_required": approval, "max_attempts": 2,
        }],
    )
    run = store.start_run(
        tenant_id="tenant-a", actor_id="requester",
        workflow_id=definition["workflow_id"], idempotency_key="ai-run-1",
        input_data={"record_ref": "record-42"},
    )
    return run


def _executor():
    orchestrator = AIOrchestrator()
    orchestrator.register_provider(FakeProvider())
    return AIWorkflowExecutor(WorkflowStore(":memory:"), orchestrator)


def test_ai_workflow_executor_claims_and_completes_capability_granted_step():
    executor = _executor()
    run = _run(executor.store)
    executor.store.grant_capability(
        tenant_id="tenant-a", actor_id="admin", principal_ref="ai-worker",
        capability="ai.generate",
    )

    completed = executor.run_step(
        tenant_id="tenant-a", run_id=run["run_id"], step_key="analyze",
        worker_ref="ai-worker", provider="fake", model="test-model",
    )

    assert completed["status"] == "succeeded"
    assert completed["steps"][0]["status"] == "succeeded"
    assert completed["steps"][0]["result"]["text"] == "AI step completed"
    assert completed["steps"][0]["result"]["adapter"] == "ai-workflow-v1"


def test_ai_workflow_executor_rejects_non_ai_adapter_without_claiming():
    executor = _executor()
    run = _run(executor.store, capability="supplier.activate")

    with pytest.raises(ValueError, match="supports only"):
        executor.run_step(
            tenant_id="tenant-a", run_id=run["run_id"], step_key="analyze",
            worker_ref="ai-worker", provider="fake", model="test-model",
        )

    current = executor.store.get_run(tenant_id="tenant-a", run_id=run["run_id"])
    assert current["steps"][0]["status"] == "queued"
    assert current["steps"][0]["attempts"] == 0


def test_ai_workflow_executor_cannot_bypass_human_approval():
    executor = _executor()
    run = _run(executor.store, approval=True)
    executor.store.grant_capability(
        tenant_id="tenant-a", actor_id="admin", principal_ref="ai-worker",
        capability="ai.generate",
    )

    with pytest.raises(ValueError, match="not ready"):
        executor.run_step(
            tenant_id="tenant-a", run_id=run["run_id"], step_key="analyze",
            worker_ref="ai-worker", provider="fake", model="test-model",
        )

    current = executor.store.get_run(tenant_id="tenant-a", run_id=run["run_id"])
    assert current["steps"][0]["status"] == "awaiting_approval"
