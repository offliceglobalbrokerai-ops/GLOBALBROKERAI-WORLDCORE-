"""Kernel integration tests for capability-gated worker control."""

import pytest

from worldcore.kernel import Kernel
from worldcore.runtime.worker_supervisor import WorkerSupervisor


class FakeWorker:
    def __init__(self) -> None:
        self.alive = False

    def start(self) -> None:
        self.alive = True

    def health(self) -> dict[str, str]:
        if not self.alive:
            raise RuntimeError("worker stopped")
        return {"status": "ready"}

    def shutdown(self, *, grace_period: float = 2.0) -> None:
        self.alive = False

    def is_alive(self) -> bool:
        return self.alive


def make_kernel(tmp_path):
    supervisor = WorkerSupervisor(worker_factory=FakeWorker)
    return Kernel(tmp_path / "control-plane.sqlite3", worker_supervisor=supervisor)


def prepare_module(kernel: Kernel, module_id: str) -> None:
    kernel.register_module(module_id, "1.0.0")
    kernel.enable_module(module_id)


def test_kernel_worker_start_requires_enabled_module_and_capability(tmp_path) -> None:
    kernel = make_kernel(tmp_path)
    kernel.register_module("agent", "1.0.0")

    with pytest.raises(PermissionError, match="not enabled"):
        kernel.start_worker("agent", "agent-worker")

    kernel.enable_module("agent")
    with pytest.raises(PermissionError, match="not granted"):
        kernel.start_worker("agent", "agent-worker")

    kernel.grant_capability("agent", "runtime.start")
    worker = kernel.start_worker("agent", "agent-worker")
    assert worker.is_alive()
    assert kernel.worker_health() == {"agent-worker": {"status": "ready"}}


def test_kernel_worker_stop_requires_ownership_and_stop_capability(tmp_path) -> None:
    kernel = make_kernel(tmp_path)
    prepare_module(kernel, "owner")
    prepare_module(kernel, "other")
    kernel.grant_capability("owner", "runtime.start")
    kernel.grant_capability("owner", "runtime.stop")
    kernel.grant_capability("other", "runtime.stop")
    kernel.start_worker("owner", "owned-worker")

    with pytest.raises(PermissionError, match="does not own"):
        kernel.stop_worker("other", "owned-worker")

    assert kernel.stop_worker("owner", "owned-worker")
    assert not kernel.stop_worker("owner", "owned-worker")


def test_kernel_prevents_disabling_or_unregistering_module_with_worker(tmp_path) -> None:
    kernel = make_kernel(tmp_path)
    prepare_module(kernel, "agent")
    kernel.grant_capability("agent", "runtime.start")
    kernel.start_worker("agent", "agent-worker")

    with pytest.raises(ValueError, match="stop module workers"):
        kernel.disable_module("agent")
    with pytest.raises(ValueError, match="stop module workers"):
        kernel.unregister_module("agent")


def test_kernel_shutdown_workers_emits_audit_event(tmp_path) -> None:
    kernel = make_kernel(tmp_path)
    prepare_module(kernel, "agent")
    kernel.grant_capability("agent", "runtime.start")
    kernel.start_worker("agent", "agent-worker")

    assert kernel.shutdown_workers() == {"agent-worker": "stopped"}
    assert kernel.worker_health() == {}
    event = next(
        item for item in kernel.list_events()
        if item["name"] == "kernel.worker.shutdown"
    )
    assert event["payload"] == {
        "module_id": "agent",
        "worker_id": "agent-worker",
        "outcome": "stopped",
    }


def test_kernel_worker_lifecycle_is_audited(tmp_path) -> None:
    kernel = make_kernel(tmp_path)
    prepare_module(kernel, "agent")
    kernel.grant_capability("agent", "runtime.start")
    kernel.grant_capability("agent", "runtime.stop")
    kernel.start_worker("agent", "agent-worker")
    kernel.stop_worker("agent", "agent-worker")

    names = [event["name"] for event in kernel.list_events()]
    assert "kernel.worker.started" in names
    assert "kernel.worker.stopped" in names


def test_kernel_check_workers_records_recovery_outcome(tmp_path) -> None:
    kernel = make_kernel(tmp_path)
    prepare_module(kernel, "agent")
    kernel.grant_capability("agent", "runtime.start")
    worker = kernel.start_worker("agent", "agent-worker")
    worker.alive = False

    assert kernel.check_workers() == {"agent-worker": "restarted"}
    event = next(
        item for item in kernel.list_events()
        if item["name"] == "kernel.worker.supervision"
    )
    assert event["payload"]["outcome"] == "restarted"
    assert event["payload"]["module_id"] == "agent"
