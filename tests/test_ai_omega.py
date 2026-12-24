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
