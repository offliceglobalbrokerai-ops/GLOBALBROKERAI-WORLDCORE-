import time
from threading import Event, Lock

import pytest

from worldcore.ai.omega import OMEGAControlPlane
from worldcore.ai.orchestrator import AIOrchestrator


class IdleWorker:
    def run_once(self):
        return None


def test_omega_is_authority_for_explicit_worker_lifecycle():
    orchestrator = AIOrchestrator()
    try:
        omega = OMEGAControlPlane(
            IdleWorker(), orchestrator, workers=2, poll_interval=0.01
        )
        initial = omega.snapshot()
        assert initial["authority"] == "OMEGA"
        assert initial["status"] == "ready"
        assert initial["execution_mode"] == "local"
        assert initial["workers"]["alive"] == 0
        assert initial["capacity_policy"]["scheduler"] == "durable_round_robin"
        assert initial["capacity_policy"]["max_running_per_scope"] == 2

        running = omega.start()
        assert running["status"] == "running"
        deadline = time.monotonic() + 2
        while omega.snapshot()["workers"]["idle_polls"] < 2 and time.monotonic() < deadline:
            time.sleep(0.005)

        stopped = omega.stop(timeout=2)
        assert stopped["status"] == "stopped"
        assert stopped["shutdown_complete"] is True
        assert stopped["workers"]["alive"] == 0
        with pytest.raises(RuntimeError, match="current state"):
            omega.start()
    finally:
        orchestrator.shutdown()


def test_omega_status_does_not_expose_task_content_or_secrets():
    orchestrator = AIOrchestrator()
    try:
        omega = OMEGAControlPlane(IdleWorker(), orchestrator)
        status = str(omega.snapshot())
        assert "prompt" not in status
        assert "result" not in status
        assert "api_key" not in status
        assert "password" not in status
    finally:
        orchestrator.shutdown()


def test_omega_stop_timeout_is_reported():
    from threading import Event

    started = Event()
    release = Event()

    class BlockingWorker:
        def run_once(self):
            started.set()
            release.wait(timeout=2)
            return None

    orchestrator = AIOrchestrator()
    omega = OMEGAControlPlane(
        BlockingWorker(), orchestrator, workers=1, poll_interval=0.01
    )
    try:
        omega.start()
        assert started.wait(timeout=2)
        stopped = omega.stop(timeout=0)
        assert stopped["shutdown_complete"] is False
        assert stopped["status"] == "stopping"
        release.set()
        assert omega.stop(timeout=2)["shutdown_complete"] is True
    finally:
        release.set()
        orchestrator.shutdown()



def test_omega_reports_degraded_when_orchestrator_is_closed():
    orchestrator = AIOrchestrator()
    omega = OMEGAControlPlane(IdleWorker(), orchestrator)
    orchestrator.shutdown()
    assert omega.snapshot()["status"] == "degraded"



def test_omega_returns_to_running_after_transient_worker_recovery():
    recovered = Event()

    class RecoveringWorker:
        def __init__(self):
            self.calls = 0

        def run_once(self):
            self.calls += 1
            if self.calls == 1:
                raise RuntimeError("temporary failure")
            recovered.set()
            return None

    orchestrator = AIOrchestrator()
    omega = OMEGAControlPlane(
        RecoveringWorker(), orchestrator, poll_interval=0.01
    )
    try:
        omega.start()
        assert recovered.wait(timeout=2)
        deadline = time.monotonic() + 2
        while (
            omega.snapshot()["workers"]["consecutive_errors"] != 0
            and time.monotonic() < deadline
        ):
            time.sleep(0.005)
        snapshot = omega.snapshot()
        assert snapshot["workers"]["worker_errors"] == 1
        assert snapshot["status"] == "running"
    finally:
        omega.stop(timeout=2)
        orchestrator.shutdown()



def test_omega_degrades_when_one_worker_exits_unexpectedly():
    class PartiallyDyingWorker:
        def __init__(self):
            self.calls = 0
            self.lock = Lock()

        def run_once(self):
            with self.lock:
                self.calls += 1
                call_number = self.calls
            if call_number == 1:
                raise SystemExit()
            return None

    orchestrator = AIOrchestrator()
    omega = OMEGAControlPlane(
        PartiallyDyingWorker(), orchestrator, workers=2, poll_interval=0.01
    )
    try:
        omega.start()
        deadline = time.monotonic() + 2
        while (
            omega.snapshot()["workers"]["alive"] == 2
            and time.monotonic() < deadline
        ):
            time.sleep(0.005)
        snapshot = omega.snapshot()
        assert snapshot["workers"]["alive"] == 1
        assert snapshot["status"] == "degraded"
    finally:
        omega.stop(timeout=2)
        orchestrator.shutdown()



def test_omega_binds_kernel_and_exposes_metadata_only_module_inventory(tmp_path):
    from worldcore.kernel.runtime import Kernel

    orchestrator = AIOrchestrator()
    kernel = Kernel(tmp_path / "omega-authority.sqlite3")
    try:
        kernel.register_module("module.alpha", "1.0.0")
        kernel.enable_module("module.alpha")
        omega = OMEGAControlPlane(IdleWorker(), orchestrator)
        assert omega.module_inventory()["status"] == "unbound"
        omega.bind_kernel(kernel)
        inventory = omega.module_inventory()
        assert inventory["authority"] == "OMEGA"
        assert inventory["status"] == "bound"
        assert inventory["count"] == 1
        assert inventory["modules"] == [{
            "module_id": "module.alpha",
            "version": "1.0.0",
            "state": "enabled",
            "dependencies": [],
            "dependency_constraints": {},
        }]
        assert omega.snapshot()["central_authority"]["count"] == 1
    finally:
        orchestrator.shutdown()


def test_omega_rejects_rebinding_to_a_different_kernel(tmp_path):
    from worldcore.kernel.runtime import Kernel

    orchestrator = AIOrchestrator()
    first = Kernel(tmp_path / "omega-first.sqlite3")
    second = Kernel(tmp_path / "omega-second.sqlite3")
    try:
        omega = OMEGAControlPlane(IdleWorker(), orchestrator)
        omega.bind_kernel(first)
        with pytest.raises(RuntimeError, match="another kernel"):
            omega.bind_kernel(second)
    finally:
        orchestrator.shutdown()



def test_omega_coordinates_dependency_safe_module_lifecycle(tmp_path):
    from worldcore.kernel.runtime import Kernel

    orchestrator = AIOrchestrator()
    kernel = Kernel(tmp_path / "omega-module-lifecycle.sqlite3")
    try:
        kernel.register_module("module.base", "1.0.0")
        kernel.register_module("module.feature", "1.0.0", ("module.base",))
        omega = OMEGAControlPlane(IdleWorker(), orchestrator)
        omega.bind_kernel(kernel)

        with pytest.raises(ValueError, match="dependencies must be enabled"):
            omega.enable_module("module.feature")

        assert omega.enable_module("module.base")["state"] == "enabled"
        assert omega.enable_module("module.feature")["state"] == "enabled"

        with pytest.raises(ValueError, match="dependents must be disabled"):
            omega.disable_module("module.base")

        assert omega.disable_module("module.feature")["state"] == "disabled"
        assert omega.disable_module("module.base")["state"] == "disabled"
    finally:
        orchestrator.shutdown()


def test_omega_lifecycle_control_requires_kernel_binding():
    orchestrator = AIOrchestrator()
    try:
        omega = OMEGAControlPlane(IdleWorker(), orchestrator)
        with pytest.raises(RuntimeError, match="not bound"):
            omega.enable_module("module.missing")
    finally:
        orchestrator.shutdown()


def test_omega_registers_and_unregisters_modules_through_kernel(tmp_path):
    from worldcore.kernel.runtime import Kernel

    orchestrator = AIOrchestrator()
    kernel = Kernel(tmp_path / "omega-module-registry.sqlite3")
    omega = OMEGAControlPlane(IdleWorker(), orchestrator)
    try:
        omega.bind_kernel(kernel)
        base = omega.register_module("module.base", "1.2.0")
        assert base["authority"] == "OMEGA"
        assert base["state"] == "registered"

        child = omega.register_module(
            "module.child", "2.0.0", ("module.base",),
            {"module.base": ">=1.0.0,<2.0.0"},
        )
        assert child["dependencies"] == ["module.base"]
        assert omega.module_inventory()["state_counts"] == {
            "registered": 2, "enabled": 0, "disabled": 0,
        }

        with pytest.raises(ValueError, match="remove dependent modules first"):
            omega.unregister_module("module.base")
        assert omega.unregister_module("module.child")["state"] == "unregistered"
        assert omega.unregister_module("module.base")["state"] == "unregistered"
        assert omega.module_inventory()["count"] == 0
    finally:
        orchestrator.shutdown()


def test_omega_registry_mutations_require_kernel_binding():
    orchestrator = AIOrchestrator()
    try:
        omega = OMEGAControlPlane(IdleWorker(), orchestrator)
        with pytest.raises(RuntimeError, match="not bound"):
            omega.register_module("module.alpha", "1.0.0")
        with pytest.raises(RuntimeError, match="not bound"):
            omega.unregister_module("module.alpha")
    finally:
        orchestrator.shutdown()


def test_omega_routes_policy_evaluation_through_durable_central_decision_service(tmp_path):
    from worldcore.kernel.policy import (
        CentralPolicyDecisionService, PolicyRequest, PolicyStore,
    )

    orchestrator = AIOrchestrator()
    omega = OMEGAControlPlane(IdleWorker(), orchestrator)
    store = PolicyStore(tmp_path / "omega-policy.sqlite3")
    service = CentralPolicyDecisionService(store)
    try:
        with pytest.raises(RuntimeError, match="not bound"):
            omega.evaluate_policy(PolicyRequest(
                principal_id="user-1", action="files.read",
                resource_type="file", resource_id="file-1",
                module_id="module.files",
            ))
        omega.bind_decision_service(service)
        result = omega.evaluate_policy(PolicyRequest(
            principal_id="user-1", action="files.read",
            resource_type="file", resource_id="file-1",
            module_id="module.files",
        ))
        assert result["authority"] == "OMEGA"
        assert result["allowed"] is False
        assert result["effect"] == "deny"
        assert result["reason"] == "no_matching_allow_rule"
        assert result["decision_id"] == 1
        assert len(store.decisions("user-1")) == 1
    finally:
        orchestrator.shutdown()


def test_omega_rejects_rebinding_policy_decision_authority(tmp_path):
    from worldcore.kernel.policy import CentralPolicyDecisionService, PolicyStore

    orchestrator = AIOrchestrator()
    first = CentralPolicyDecisionService(PolicyStore(tmp_path / "first.sqlite3"))
    second = CentralPolicyDecisionService(PolicyStore(tmp_path / "second.sqlite3"))
    try:
        omega = OMEGAControlPlane(IdleWorker(), orchestrator)
        omega.bind_decision_service(first)
        with pytest.raises(RuntimeError, match="another decision service"):
            omega.bind_decision_service(second)
    finally:
        orchestrator.shutdown()


def test_omega_persists_agent_registry_and_seeds_workforce_profiles(tmp_path):
    orchestrator = AIOrchestrator()
    database = tmp_path / "omega-agents.sqlite3"
    try:
        omega = OMEGAControlPlane(
            IdleWorker(), orchestrator, agent_registry_path=database
        )
        inventory = omega.agent_inventory()
        assert inventory["count"] >= 12
        assert any(a["agent_id"] == "research-analyst" for a in inventory["agents"])
        created = omega.register_agent(
            "compliance-reviewer", "Compliance Reviewer",
            "Reviews structured compliance evidence.",
            ["document-review", "risk-classification"],
            ["compliance", "analysis"], "L0", "1.0.0",
        )
        assert created["state"] == "enabled"
        assert created["source"] == "operator"
        assert omega.set_agent_enabled("compliance-reviewer", False)["state"] == "disabled"
        restarted = OMEGAControlPlane(
            IdleWorker(), orchestrator, agent_registry_path=database
        )
        restored = next(
            a for a in restarted.agent_inventory()["agents"]
            if a["agent_id"] == "compliance-reviewer"
        )
        assert restored["state"] == "disabled"
    finally:
        orchestrator.shutdown()


def test_omega_agent_registry_rejects_invalid_profiles_and_duplicate_ids(tmp_path):
    orchestrator = AIOrchestrator()
    try:
        omega = OMEGAControlPlane(
            IdleWorker(), orchestrator, agent_registry_path=tmp_path / "agents.sqlite3"
        )
        with pytest.raises(ValueError):
            omega.register_agent(
                "Invalid ID", "Bad", "", ["x"], ["y"]
            )
        omega.register_agent("unique-agent", "Unique", "", ["review"], ["analysis"])
        with pytest.raises(Exception):
            omega.register_agent("unique-agent", "Duplicate", "", ["review"], ["analysis"])
    finally:
        orchestrator.shutdown()


def test_omega_agent_coordination_scheduler_review_and_persistent_journal(tmp_path):
    orchestrator=AIOrchestrator()
    try:
        omega=OMEGAControlPlane(IdleWorker(),orchestrator,agent_registry_path=tmp_path/"omega.db")
        planned=omega.coordinate_agent_task("Analyze market entry","analysis",priority=25,requested_by="operator")
        assert planned["status"]=="queued" and planned["execution_started"] is False
        claimed=omega.claim_agent_task(planned["task_id"],"coordinator-1")
        assert claimed["status"]=="running"
        reviewed=omega.review_agent_result(planned["task_id"],{"summary":"Evidence reviewed"},"reviewer-1","accepted")
        assert reviewed["status"]=="completed"
        assert omega.agent_task_queue()["tasks"][0]["status"]=="completed"
        cmd=omega.journal_command("module.enable","operator",{"module_id":"x"},"idem-1")
        duplicate=omega.journal_command("module.enable","operator",{"module_id":"x"},"idem-1")
        assert duplicate["duplicate"] is True and duplicate["command_id"]==cmd["command_id"]
        reopened=OMEGAControlPlane(IdleWorker(),orchestrator,agent_registry_path=tmp_path/"omega.db")
        assert reopened.command_journal()["count"]==1
    finally:
        orchestrator.shutdown()


def test_omega_requires_explicit_approval_for_sensitive_operations(tmp_path):
    orchestrator=AIOrchestrator()
    try:
        omega=OMEGAControlPlane(IdleWorker(),orchestrator,agent_registry_path=tmp_path/"omega.db")
        request=omega.request_operation_approval("payment","user-1","Pay invoice 123")
        assert request["status"]=="pending" and request["execution_started"] is False
        decision=omega.decide_operation_approval(request["approval_id"],"admin-1","approved","Reviewed")
        assert decision["status"]=="approved"
        assert decision["execution_started"] is False
        assert omega.approval_queue()["approvals"][0]["status"]=="approved"
    finally:
        orchestrator.shutdown()


def test_omega_recovery_is_bounded_and_never_restarts_automatically(tmp_path):
    orchestrator=AIOrchestrator()
    try:
        omega=OMEGAControlPlane(IdleWorker(),orchestrator,agent_registry_path=tmp_path/"omega.db")
        recovery=omega.record_component_failure("agent.research","provider_timeout",max_attempts=2)
        assert recovery["automatic_restart"] is False
        retry=omega.advance_recovery(recovery["recovery_id"],"retryable_failure","timeout")
        assert retry["status"]=="scheduled" and retry["restart_executed"] is False
        exhausted=omega.advance_recovery(recovery["recovery_id"],"retryable_failure","timeout")
        assert exhausted["status"]=="exhausted"
        assert omega.operational_monitor()["recovery_states"]["exhausted"]==1
    finally:
        orchestrator.shutdown()


def test_omega_monitor_reports_agent_tasks_and_pending_approvals(tmp_path):
    orchestrator=AIOrchestrator()
    try:
        omega=OMEGAControlPlane(IdleWorker(),orchestrator,agent_registry_path=tmp_path/"omega.db")
        omega.coordinate_agent_task("Write a report","writing")
        omega.request_operation_approval("publish","user-1","Publish report")
        monitor=omega.operational_monitor()
        assert monitor["agent_tasks"]["queued"]==1
        assert monitor["pending_approvals"]==1
    finally:
        orchestrator.shutdown()


def test_omega_scheduler_claims_highest_priority_first_and_journals_outcome(tmp_path):
    orchestrator=AIOrchestrator()
    try:
        omega=OMEGAControlPlane(IdleWorker(),orchestrator,agent_registry_path=tmp_path/"omega.db")
        low=omega.coordinate_agent_task("Low priority research","research",priority=1)
        high=omega.coordinate_agent_task("Urgent research","research",priority=90)
        claimed=omega.claim_next_agent_task("scheduler-1")
        assert claimed["task_id"]==high["task_id"]
        command=omega.journal_command("report.generate","operator",{"format":"pdf"})
        running=omega.transition_command(command["command_id"],"running")
        assert running["status"]=="running"
        completed=omega.transition_command(command["command_id"],"completed",{"artifact":"report.pdf"})
        assert completed["status"]=="completed"
        assert omega.agent_task_queue()["tasks"][0]["task_id"]==high["task_id"]
        assert low["task_id"] != high["task_id"]
    finally:
        orchestrator.shutdown()
