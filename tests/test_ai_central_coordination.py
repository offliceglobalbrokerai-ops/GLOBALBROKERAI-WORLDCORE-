import asyncio
import sqlite3
from dataclasses import dataclass

import pytest

from worldcore.ai.central_coordination import (
    CentralCoordinationRuntime,
    SUBFUNCTIONS,
    UnknownSubfunction,
    UnsupportedSubfunctionOperation,
)
from worldcore.ai.orchestrator import AIOrchestrator
from worldcore.ai.providers import ProviderResponse
from worldcore.database import TaskStore
from worldcore.ai.coordination_evidence import CoordinationEvidenceStore
from worldcore.omega_coordination import OmegaWorkflowStore


@dataclass
class FakeProvider:
    name: str = "local-test"

    def generate(self, prompt: str, *, model: str, timeout: float = 60.0) -> ProviderResponse:
        return ProviderResponse(text=f"{model}:{prompt}", provider=self.name, model=model)


@pytest.fixture
def runtime(tmp_path):
    orchestrator = AIOrchestrator()
    orchestrator.register_provider(FakeProvider())
    return CentralCoordinationRuntime(orchestrator, TaskStore(tmp_path / "tasks.db"))


def test_catalog_contains_500_unique_subfunctions():
    ids = [item.subfunction_id for item in SUBFUNCTIONS]
    assert len(ids) == 500
    assert len(set(ids)) == 500
    assert ids[0] == "001.001"
    assert ids[-1] == "001.500"


def test_all_subfunctions_belong_directly_to_one_main_function(runtime):
    items = runtime.list_subfunctions()
    assert len(items) == 500
    assert {item["main_function"] for item in items} == {
        "001. AI Orchestrator – Central AI Coordination"
    }
    assert runtime.list_subfunctions(domain="central_ai_coordination") == items
    assert runtime.list_subfunctions(domain="separate_area") == []


def test_list_and_status_expose_registry(runtime):
    items = runtime.list_subfunctions()
    assert len(items) == 500
    assert runtime.status()["registered_subfunctions"] == 500


def test_control_subfunction_returns_live_status(runtime):
    result = runtime.execute("001.001", action="status")
    assert result["registered_subfunctions"] == 500
    assert result["providers"] == ["local-test"]


def test_model_subfunction_lists_provider_and_generates(runtime):
    assert runtime.execute("001.051", action="list") == {"providers": ["local-test"]}
    result = runtime.execute(
        "001.051",
        action="generate",
        payload={"prompt": "hello", "provider": "local-test", "model": "tiny", "tenant_id": "user-1"},
    )
    assert result["text"] == "tiny:hello"


def test_request_subfunction_validates_explicit_routing(runtime):
    result = runtime.execute(
        "001.101",
        action="validate",
        payload={"prompt": "hello", "provider": "local-test", "model": "tiny", "tenant_id": "user-1"},
    )
    assert result["valid"] is True
    with pytest.raises(ValueError):
        runtime.execute("001.101", action="validate", payload={"prompt": " "})


def test_task_subfunction_creates_and_lists_persisted_task(runtime):
    created = runtime.execute(
        "001.301",
        action="create",
        payload={"prompt": "hello", "provider": "local-test", "model": "tiny", "tenant_id": "user-1"},
    )
    listed = runtime.execute("001.301", action="list", payload={"tenant_id": "user-1"})
    assert created["status"] == "queued"
    assert listed["tasks"][0]["task_id"] == created["task_id"]


def test_unknown_ids_and_unsupported_actions_are_rejected(runtime):
    with pytest.raises(UnknownSubfunction):
        runtime.execute("001.501", action="inspect")
    with pytest.raises(UnsupportedSubfunctionOperation):
        runtime.execute("001.251", action="generate")


def test_generation_rejects_invalid_timeout(runtime):
    with pytest.raises(ValueError):
        runtime.execute(
            "001.051",
            action="generate",
            payload={
                "prompt": "hello",
                "provider": "local-test",
                "model": "tiny",
                "timeout": True,
            },
        )



def test_task_operations_require_tenant_scope(runtime):
    with pytest.raises(ValueError, match="tenant_id is required"):
        runtime.execute(
            "001.301",
            action="create",
            payload={"prompt": "hello", "provider": "local-test", "model": "tiny"},
        )
    with pytest.raises(ValueError, match="tenant_id is required"):
        runtime.execute("001.301", action="list")



def test_task_lists_are_isolated_between_tenants(runtime):
    first = runtime.execute(
        "001.301",
        action="create",
        payload={
            "prompt": "private task A",
            "provider": "local-test",
            "model": "tiny",
            "tenant_id": "tenant-A",
        },
    )
    second = runtime.execute(
        "001.301",
        action="create",
        payload={
            "prompt": "private task B",
            "provider": "local-test",
            "model": "tiny",
            "tenant_id": "tenant-B",
        },
    )
    first_tasks = runtime.execute(
        "001.301", action="list", payload={"tenant_id": "tenant-A"}
    )["tasks"]
    second_tasks = runtime.execute(
        "001.301", action="list", payload={"tenant_id": "tenant-B"}
    )["tasks"]
    assert [task["task_id"] for task in first_tasks] == [first["task_id"]]
    assert [task["task_id"] for task in second_tasks] == [second["task_id"]]



def test_agent_registry_is_connected_to_central_runtime(runtime):
    class FakeAgentFleet:
        def has_handler(self, agent_id):
            return agent_id in {"agent-01", "agent-40"}

        def status(self):
            return {
                "agent_count": 40,
                "configured_handler_count": 2,
                "max_concurrency": 4,
                "execution_mode": "durable_sqlite_queue_explicit_handler_adapter_required",
            }

    runtime.agent_fleet = FakeAgentFleet()
    listed = runtime.execute("001.251", action="list")
    assert listed["total"] == 40
    assert listed["agents"][0]["handler_configured"] is True
    assert listed["agents"][1]["handler_configured"] is False
    status = runtime.execute("001.251", action="status")
    assert status["available"] is True
    assert status["configured_handler_count"] == 2
    assert runtime.execute("001.251", action="inspect")["runtime_status"] == "shared_runtime_connected"


def test_agent_runtime_reports_unavailable_without_attached_fleet(runtime):
    result = runtime.execute("001.251", action="status")
    assert result["available"] is False
    assert result["agent_count"] == 40



def test_monitoring_reads_sanitized_omega_operational_status(runtime):
    class FakeOmega:
        def status(self):
            return {
                "readiness": "development",
                "production_ready": False,
                "module_count": 12,
                "enabled_count": 8,
                "agent_count": 40,
                "agent_fleet": {
                    "configured_handler_count": 3,
                    "queued_count": 2,
                    "running_count": 1,
                    "failed_count": 4,
                },
                "agent_coordination": {
                    "workflow_count": 6,
                    "status_counts": {"queued": 2, "completed": 4},
                },
            }

        def audit_integrity(self):
            return {"valid": True, "checked_entries": 9}

    runtime.omega_control_plane = FakeOmega()
    result = runtime.execute("001.451", action="status")
    assert result["available"] is True
    assert result["read_only"] is True
    assert result["failed_agent_tasks"] == 4
    assert result["workflow_status_counts"] == {"queued": 2, "completed": 4}
    assert "tasks" not in result


def test_monitoring_reports_unavailable_without_omega(runtime):
    result = runtime.execute("001.451", action="status")
    assert result == {
        "available": False,
        "reason": "omega_control_plane_not_attached",
    }


def test_monitoring_audit_integrity_uses_omega_read_only_verifier(runtime):
    class FakeOmega:
        def audit_integrity(self):
            return {"valid": True, "checked_entries": 3}

    runtime.omega_control_plane = FakeOmega()
    assert runtime.execute("001.451", action="audit_integrity") == {
        "valid": True,
        "checked_entries": 3,
    }


def test_omega_workflow_store_isolates_tenants_and_migrates_schema(tmp_path):
    store = OmegaWorkflowStore(tmp_path / "workflows.db")
    for workflow_id, tenant_id in (("wf-a", "tenant-A"), ("wf-b", "tenant-B")):
        store.create(
            {
                "workflow_id": workflow_id,
                "tenant_id": tenant_id,
                "objective": f"objective-{tenant_id}",
                "domain": "general",
                "risk_level": "low",
                "status": "queued",
                "approval_required": False,
                "plan": {"objective": f"objective-{tenant_id}"},
            },
            [],
        )
    assert [item["workflow_id"] for item in store.list(tenant_id="tenant-A")] == ["wf-a"]
    assert [item["workflow_id"] for item in store.list(tenant_id="tenant-B")] == ["wf-b"]
    assert store.get("wf-b", tenant_id="tenant-A") is None
    assert store.get("wf-a", tenant_id="tenant-A")["tenant_id"] == "tenant-A"


def test_workflow_runtime_uses_tenant_scoped_omega_access(runtime):
    class FakeOmega:
        records = {
            "wf-a": {"workflow_id": "wf-a", "tenant_id": "tenant-A"},
            "wf-b": {"workflow_id": "wf-b", "tenant_id": "tenant-B"},
        }

        def list_agent_workflows(self, limit, tenant_id=None):
            return [item for item in self.records.values() if item["tenant_id"] == tenant_id][:limit]

        def get_agent_workflow(self, workflow_id, tenant_id=None):
            item = self.records.get(workflow_id)
            if item is None or item["tenant_id"] != tenant_id:
                raise KeyError("Workflow not found")
            return item

        def create_agent_workflow(self, objective, max_attempts, tenant_id="system"):
            return {"objective": objective, "max_attempts": max_attempts, "tenant_id": tenant_id}

    runtime.omega_control_plane = FakeOmega()
    visible = runtime.execute("001.401", action="list", payload={"tenant_id": "tenant-A"})
    assert [item["workflow_id"] for item in visible["workflows"]] == ["wf-a"]
    with pytest.raises(KeyError):
        runtime.execute(
            "001.401",
            action="get",
            payload={"tenant_id": "tenant-A", "workflow_id": "wf-b"},
        )
    created = runtime.execute(
        "001.401",
        action="create",
        payload={"tenant_id": "tenant-A", "objective": "plan a safe task"},
    )
    assert created["tenant_id"] == "tenant-A"


def test_process_subfunction_executes_only_tenant_scoped_task(runtime):
    class FakeWorker:
        def __init__(self):
            self.calls = []

        def run_task(self, task_id, *, tenant_id=None):
            self.calls.append((task_id, tenant_id))
            return {"task_id": task_id, "status": "succeeded"}

    worker = FakeWorker()
    runtime.task_worker = worker
    result = runtime.execute(
        "001.151",
        action="run_task",
        payload={"task_id": "task-1", "tenant_id": "tenant-A"},
    )
    assert result == {
        "claimed": True,
        "task": {"task_id": "task-1", "status": "succeeded"},
    }
    assert worker.calls == [("task-1", "tenant-A")]


def test_process_execution_requires_tenant_scope(runtime):
    class FakeWorker:
        def run_task(self, task_id, *, tenant_id=None):
            raise AssertionError("worker must not run without tenant scope")

    runtime.task_worker = FakeWorker()
    with pytest.raises(ValueError, match="tenant_id is required"):
        runtime.execute(
            "001.151",
            action="run_task",
            payload={"task_id": "task-1"},
        )


def test_async_workflow_dispatch_checks_tenant_before_execution(runtime):
    class FakeOmega:
        def __init__(self):
            self.dispatched = []

        def get_agent_workflow(self, workflow_id, tenant_id=None):
            if workflow_id != "wf-owned" or tenant_id != "tenant-A":
                raise KeyError("Workflow not found")
            return {"workflow_id": workflow_id, "tenant_id": tenant_id}

        async def dispatch_agent_workflow(self, workflow_id, tenant_id=None):
            self.dispatched.append((workflow_id, tenant_id))
            return {"workflow_id": workflow_id, "status": "completed"}

    omega = FakeOmega()
    runtime.omega_control_plane = omega
    result = asyncio.run(
        runtime.execute_async(
            "001.401",
            action="dispatch",
            payload={"workflow_id": "wf-owned", "tenant_id": "tenant-A"},
        )
    )
    assert result == {"workflow_id": "wf-owned", "status": "completed"}
    assert omega.dispatched == [("wf-owned", "tenant-A")]
    with pytest.raises(KeyError):
        asyncio.run(
            runtime.execute_async(
                "001.401",
                action="dispatch",
                payload={"workflow_id": "wf-owned", "tenant_id": "tenant-B"},
            )
        )
    assert omega.dispatched == [("wf-owned", "tenant-A")]


def test_catalog_preserves_ten_subgroups_under_one_main_function(runtime):
    items = runtime.list_subfunctions()
    groups = {item["group"] for item in items}
    assert groups == {
        "Central AI Control",
        "AI Systems Coordination",
        "Request Management",
        "Process Coordination",
        "Model Collaboration Control",
        "AI Agent Coordination",
        "Central Task Distribution",
        "Priority & Dependency Control",
        "Workflow Coordination",
        "Central Oversight & Control",
    }
    assert len({item["main_function"] for item in items}) == 1


def test_model_collaboration_compares_explicit_routes_without_fallback(runtime):
    result = runtime.execute(
        "001.201",
        action="compare",
        payload={
            "prompt": "compare this",
            "routes": [
                {"provider": "local-test", "model": "small"},
                {"provider": "missing-provider", "model": "large"},
            ],
        },
    )
    assert result["comparison_count"] == 2
    assert result["success_count"] == 1
    assert result["failure_count"] == 1
    assert result["results"][0]["text"] == "small:compare this"
    assert result["results"][1]["error"]
    assert result["fallback_used"] is False


def test_model_collaboration_rejects_duplicate_or_implicit_routes(runtime):
    with pytest.raises(ValueError, match="must be unique"):
        runtime.execute(
            "001.201",
            action="compare",
            payload={
                "prompt": "compare",
                "routes": [
                    {"provider": "local-test", "model": "same"},
                    {"provider": "local-test", "model": "same"},
                ],
            },
        )
    with pytest.raises(ValueError, match="explicit provider"):
        runtime.execute(
            "001.201",
            action="compare",
            payload={
                "prompt": "compare",
                "routes": [{"provider": "local-test", "model": "same"}, {"model": "other"}],
            },
        )


def test_priority_and_dependencies_gate_task_execution(runtime):
    first = runtime.execute(
        "001.301",
        action="create",
        payload={
            "prompt": "prerequisite",
            "provider": "local-test",
            "model": "tiny",
            "tenant_id": "tenant-A",
        },
    )
    dependent = runtime.execute(
        "001.301",
        action="create",
        payload={
            "prompt": "dependent",
            "provider": "local-test",
            "model": "tiny",
            "tenant_id": "tenant-A",
            "priority": 8,
            "depends_on": [first["task_id"]],
        },
    )
    pending = runtime.execute(
        "001.351",
        action="inspect",
        payload={"task_id": dependent["task_id"], "tenant_id": "tenant-A"},
    )
    assert pending["ready"] is False
    assert pending["dependencies"][0]["task_id"] == first["task_id"]

    claimed = runtime.task_store.claim_task(first["task_id"], tenant_id="tenant-A")
    assert claimed is not None
    completed = runtime.task_store.set_task_state(
        first["task_id"], "succeeded", result="done", claim_token=claimed["claim_token"]
    )
    assert completed["status"] == "succeeded"
    ready = runtime.execute(
        "001.351",
        action="inspect",
        payload={"task_id": dependent["task_id"], "tenant_id": "tenant-A"},
    )
    assert ready["ready"] is True


def test_task_priority_changes_queue_order(runtime):
    low = runtime.task_store.create_task(
        prompt="low", provider="local-test", model="tiny", tenant_id="tenant-A", priority=1
    )
    high = runtime.task_store.create_task(
        prompt="high", provider="local-test", model="tiny", tenant_id="tenant-A", priority=9
    )
    claimed = runtime.task_store.claim_task(tenant_id="tenant-A")
    assert claimed["task_id"] == high["task_id"]
    assert low["task_id"] != claimed["task_id"]


def test_task_dependency_cycle_is_rejected(runtime):
    first = runtime.task_store.create_task(
        prompt="first", provider="local-test", model="tiny", tenant_id="tenant-A"
    )
    second = runtime.task_store.create_task(
        prompt="second", provider="local-test", model="tiny", tenant_id="tenant-A",
        depends_on=[first["task_id"]],
    )
    with pytest.raises(ValueError, match="cycle"):
        runtime.task_store.add_task_dependency(
            first["task_id"], second["task_id"], tenant_id="tenant-A"
        )


def test_task_distribution_inspection_and_summary_are_tenant_scoped(runtime):
    task = runtime.execute(
        "001.301",
        action="create",
        payload={
            "prompt": "private tenant task",
            "provider": "local-test",
            "model": "tiny",
            "tenant_id": "tenant-A",
            "priority": 7,
        },
    )
    summary = runtime.execute(
        "001.301", action="queue_summary", payload={"tenant_id": "tenant-A"}
    )
    assert summary["task_count"] == 1
    assert summary["status_counts"] == {"queued": 1}
    assert summary["priority_counts"] == {"7": 1}
    inspected = runtime.execute(
        "001.301",
        action="inspect",
        payload={"tenant_id": "tenant-A", "task_id": task["task_id"]},
    )
    assert inspected["task"]["priority"] == 7
    with pytest.raises(KeyError):
        runtime.execute(
            "001.301",
            action="inspect",
            payload={"tenant_id": "tenant-B", "task_id": task["task_id"]},
        )


def test_catalog_has_500_unique_named_capabilities(runtime):
    items = runtime.list_subfunctions()
    assert len(items) == 500
    assert len({item["name"] for item in items}) == 500
    assert len({item["capability_key"] for item in items}) == 500
    assert all(item["description"] and item["capability_action"] for item in items)
    assert {item["group"] for item in items} == {
        "Central AI Control",
        "AI Systems Coordination",
        "Request Management",
        "Process Coordination",
        "Model Collaboration Control",
        "AI Agent Coordination",
        "Central Task Distribution",
        "Priority & Dependency Control",
        "Workflow Coordination",
        "Central Oversight & Control",
    }


def test_execution_records_started_and_successful_evidence(runtime):
    runtime.execute(
        "001.001", action="status", payload={"tenant_id": "tenant-A"}
    )
    entries = runtime.evidence_store.list(tenant_id="tenant-A", limit=10)
    assert [item["outcome"] for item in entries] == ["succeeded", "started"]
    assert all(item["subfunction_id"] == "001.001" for item in entries)
    assert runtime.evidence_store.verify()["valid"] is True


def test_failed_execution_is_recorded_and_evidence_is_tenant_scoped(runtime):
    with pytest.raises(UnknownSubfunction):
        runtime.execute(
            "001.501", action="inspect", payload={"tenant_id": "tenant-A"}
        )
    assert [item["outcome"] for item in runtime.evidence_store.list(
        tenant_id="tenant-A", limit=10
    )] == ["failed", "started"]
    assert runtime.evidence_store.list(tenant_id="tenant-B", limit=10) == []
    assert runtime.evidence_store.verify()["valid"] is True


def test_evidence_ledger_rejects_mutation(tmp_path):
    path = tmp_path / "evidence.db"
    store = CoordinationEvidenceStore(path)
    store.append(
        tenant_id="tenant-A", subfunction_id="001.001", action="inspect",
        outcome="started",
    )
    with sqlite3.connect(path) as connection:
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            connection.execute(
                "UPDATE ai_orchestrator_evidence SET action='tampered' WHERE evidence_id=1"
            )
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            connection.execute(
                "DELETE FROM ai_orchestrator_evidence WHERE evidence_id=1"
            )
    assert store.verify()["valid"] is True
