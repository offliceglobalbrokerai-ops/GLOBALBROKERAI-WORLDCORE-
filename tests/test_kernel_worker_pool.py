"""Bounded kernel worker pool tests."""


class TenantRequest:
    def __init__(self, tenant_id="tenant-default"):
        self.tenant_id = tenant_id


def _request(tenant_id="tenant-default"):
    return TenantRequest(tenant_id)
from threading import Barrier, Event

import pytest

from worldcore.kernel.worker_pool import (
    KernelWorkerPool,
    WorkerPoolClosed,
    WorkerPoolFull,
)


class BlockingSupervisor:
    def __init__(self):
        self.started = Event()
        self.release = Event()

    def run(self, execution_id, request):
        self.started.set()
        if not self.release.wait(timeout=3):
            raise TimeoutError("test worker was not released")
        return {"execution_id": execution_id, "status": "succeeded"}


def test_worker_pool_rejects_overload_and_recovers_capacity():
    supervisor = BlockingSupervisor()
    pool = KernelWorkerPool(supervisor, max_workers=1, max_pending=1)
    first = pool.submit("execution-1", _request())
    assert supervisor.started.wait(timeout=2)
    with pytest.raises(WorkerPoolFull):
        pool.submit("execution-2", _request("tenant-b"))
    supervisor.release.set()
    assert first.result(timeout=2)["status"] == "succeeded"
    second = pool.submit("execution-2", _request())
    assert second.result(timeout=2)["execution_id"] == "execution-2"
    pool.shutdown()


def test_worker_pool_rejects_submit_after_shutdown():
    pool = KernelWorkerPool(BlockingSupervisor(), max_workers=1, max_pending=1)
    pool.shutdown()
    with pytest.raises(WorkerPoolClosed):
        pool.submit("execution-1", object())


@pytest.mark.parametrize(
    ("max_workers", "max_pending"),
    [(0, 1), (1, 0), (True, 2), (2, 1)],
)
def test_worker_pool_rejects_invalid_capacity(max_workers, max_pending):
    with pytest.raises(ValueError):
        KernelWorkerPool(BlockingSupervisor(), max_workers=max_workers, max_pending=max_pending)


class ConcurrentSupervisor:
    def __init__(self, participants):
        self.barrier = Barrier(participants)

    def run(self, execution_id, request):
        self.barrier.wait(timeout=2)
        return {"execution_id": execution_id, "status": "succeeded"}


def test_worker_pool_runs_multiple_tasks_concurrently():
    pool = KernelWorkerPool(ConcurrentSupervisor(2), max_workers=2, max_pending=2)
    first = pool.submit("parallel-1", _request("tenant-a"))
    second = pool.submit("parallel-2", _request("tenant-b"))
    assert first.result(timeout=3)["status"] == "succeeded"
    assert second.result(timeout=3)["status"] == "succeeded"
    pool.shutdown()



class CancellableSupervisor:
    def __init__(self):
        self.started = Event()
        self.cancelled = Event()

    def run(self, execution_id, request):
        self.started.set()
        self.cancelled.wait(timeout=3)
        return {"execution_id": execution_id, "status": "cancelled"}

    def cancel(self, execution_id):
        self.cancelled.set()
        return True


def test_worker_pool_requests_cancellation_of_running_execution():
    supervisor = CancellableSupervisor()
    pool = KernelWorkerPool(supervisor, max_workers=1, max_pending=1)
    future = pool.submit("execution-cancel", _request())
    assert supervisor.started.wait(timeout=2)
    assert pool.cancel("execution-cancel") is True
    assert future.result(timeout=2)["status"] == "cancelled"
    assert pool.cancel("execution-cancel") is False
    pool.shutdown()


def test_worker_pool_cancels_queued_future_and_releases_capacity():
    supervisor = BlockingSupervisor()
    pool = KernelWorkerPool(supervisor, max_workers=1, max_pending=2)
    running = pool.submit("running", _request("tenant-a"))
    assert supervisor.started.wait(timeout=2)
    queued = pool.submit("queued", _request("tenant-b"))
    assert pool.cancel("queued") is True
    assert queued.cancelled()
    replacement = pool.submit("replacement", _request("tenant-c"))
    supervisor.release.set()
    assert running.result(timeout=2)["status"] == "succeeded"
    assert replacement.result(timeout=2)["status"] == "succeeded"
    pool.shutdown()


@pytest.mark.parametrize("execution_id", ["", "   ", "x" * 129, None])
def test_worker_pool_rejects_invalid_execution_id(execution_id):
    pool = KernelWorkerPool(BlockingSupervisor(), max_workers=1, max_pending=1)
    with pytest.raises(ValueError, match="execution_id"):
        pool.submit(execution_id, object())
    pool.shutdown()


def test_worker_pool_snapshot_reports_point_in_time_queue_counts():
    supervisor = BlockingSupervisor()
    pool = KernelWorkerPool(supervisor, max_workers=1, max_pending=2)
    running = pool.submit("snapshot-running", _request("tenant-a"))
    assert supervisor.started.wait(timeout=2)
    queued = pool.submit("snapshot-queued", _request("tenant-b"))

    snapshot = pool.snapshot()
    assert snapshot["pending"] == 2
    assert snapshot["running"] == 1
    assert snapshot["queued"] == 1
    assert snapshot["max_pending"] == 2
    assert snapshot["counts_consistent"] is False

    assert pool.cancel("snapshot-queued") is True
    supervisor.release.set()
    running.result(timeout=2)
    assert queued.cancelled()
    pool.shutdown()


def test_stale_cancel_does_not_target_reused_execution_id():
    from threading import Thread

    class ReusableIdSupervisor:
        def __init__(self):
            self.started = [Event(), Event()]
            self.release = [Event(), Event()]
            self.calls = 0
            self.cancel_calls = []

        def run(self, execution_id, request):
            index = self.calls
            self.calls += 1
            self.started[index].set()
            assert self.release[index].wait(timeout=3)
            return {"execution_id": execution_id, "run": index}

        def cancel(self, execution_id):
            self.cancel_calls.append(execution_id)
            return True

    supervisor = ReusableIdSupervisor()
    pool = KernelWorkerPool(supervisor, max_workers=1, max_pending=1)
    first = pool.submit("reused-id", _request())
    assert supervisor.started[0].wait(timeout=2)

    cancel_entered = Event()
    allow_cancel = Event()

    def delayed_cancel():
        cancel_entered.set()
        assert allow_cancel.wait(timeout=2)
        return False

    first.cancel = delayed_cancel
    cancel_result = []
    cancel_thread = Thread(target=lambda: cancel_result.append(pool.cancel("reused-id")))
    cancel_thread.start()
    assert cancel_entered.wait(timeout=2)

    supervisor.release[0].set()
    assert first.result(timeout=2)["run"] == 0
    second = pool.submit("reused-id", _request())
    assert supervisor.started[1].wait(timeout=2)

    allow_cancel.set()
    cancel_thread.join(timeout=2)
    assert not cancel_thread.is_alive()
    assert cancel_result == [False]
    assert supervisor.cancel_calls == []

    supervisor.release[1].set()
    assert second.result(timeout=2)["run"] == 1
    pool.shutdown()


def test_worker_pool_enforces_per_tenant_pending_limit_and_releases_it():
    supervisor = BlockingSupervisor()
    pool = KernelWorkerPool(
        supervisor, max_workers=1, max_pending=3, max_pending_per_tenant=1,
    )

    first = pool.submit("tenant-a-1", _request("tenant-a"))
    assert supervisor.started.wait(timeout=2)
    with pytest.raises(WorkerPoolFull, match="tenant"):
        pool.submit("tenant-a-2", TenantRequest("tenant-a"))
    second_tenant = pool.submit("tenant-b-1", _request("tenant-b"))
    assert pool.snapshot()["tenant_pending"] == {"tenant-a": 1, "tenant-b": 1}

    supervisor.release.set()
    assert first.result(timeout=2)["status"] == "succeeded"
    assert second_tenant.result(timeout=2)["status"] == "succeeded"
    replacement = pool.submit("tenant-a-2", TenantRequest("tenant-a"))
    assert replacement.result(timeout=2)["status"] == "succeeded"
    pool.shutdown()


def test_worker_pool_rejects_missing_tenant_identity():
    pool = KernelWorkerPool(BlockingSupervisor(), max_workers=1, max_pending=1)
    with pytest.raises(ValueError, match="tenant_id"):
        pool.submit("missing-tenant", object())
    pool.shutdown()


def test_worker_pool_validates_per_tenant_capacity():
    with pytest.raises(ValueError, match="max_pending_per_tenant"):
        KernelWorkerPool(
            BlockingSupervisor(), max_workers=1, max_pending=2,
            max_pending_per_tenant=3,
        )


@pytest.mark.parametrize("tenant_id", ["", "   ", "x" * 129, None, 7])
def test_worker_pool_rejects_invalid_tenant_identity(tenant_id):
    pool = KernelWorkerPool(BlockingSupervisor(), max_workers=1, max_pending=1)
    with pytest.raises(ValueError, match="tenant_id"):
        pool.submit("invalid-tenant", TenantRequest(tenant_id))
    pool.shutdown()


def test_cancelling_queued_future_persists_cancelled_execution(tmp_path):
    from worldcore.kernel import Kernel
    from worldcore.kernel.execution import ExecutionRequest
    from worldcore.kernel.supervisor import ExecutionSupervisor
    from worldcore.kernel.execution import KernelExecutionGateway
    from worldcore.plugins.sandbox import PluginProcessSupervisor

    kernel = Kernel(tmp_path / "queued-cancel.sqlite3")
    kernel.register_module("plugin.sample", "1.0.0")
    kernel.enable_module("plugin.sample")
    kernel.grant_tenant_capability("tenant.sample", "plugin.sample", "plugin.execute")
    kernel.resources.set_module_limits("plugin.sample", cpu_units=10, memory_mb=128)
    supervisor = ExecutionSupervisor(
        kernel, KernelExecutionGateway(kernel, PluginProcessSupervisor())
    )
    request = ExecutionRequest(
        tenant_id="tenant.sample", module_id="plugin.sample", plugin_id="sample.plugin",
        version="1.0.0", permission="plugin.execute", package_root=str(tmp_path),
        entrypoint="main.py", payload={},
    )
    supervisor.prepare("cancel-queued-pool", request)
    # Hold the only worker so the target future remains queued.
    blocker_started = Event()
    release_blocker = Event()
    class BlockingSupervisor:
        def __init__(self):
            self.calls = 0
        def run(self, execution_id, request):
            self.calls += 1
            if execution_id == "blocker":
                blocker_started.set()
                release_blocker.wait(timeout=2)
                return {"status": "succeeded"}
            return supervisor.run(execution_id, request)
        def cancel(self, execution_id):
            return supervisor.cancel(execution_id)
        def cancel_queued(self, execution_id):
            return supervisor.cancel_queued(execution_id)

    pool = KernelWorkerPool(BlockingSupervisor(), max_workers=1, max_pending=2)
    blocker_request = ExecutionRequest(
        tenant_id="tenant.sample", module_id="plugin.sample", plugin_id="sample.plugin",
        version="1.0.0", permission="plugin.execute", package_root=str(tmp_path),
        entrypoint="main.py", payload={},
    )
    pool.submit("blocker", blocker_request)
    assert blocker_started.wait(timeout=2)
    pool.submit("cancel-queued-pool", request)
    assert pool.cancel("cancel-queued-pool") is True
    assert supervisor.get("cancel-queued-pool")["status"] == "cancelled"
    assert kernel.store.audit_integrity()["ok"] is True
    release_blocker.set()
    pool.shutdown(wait=True, cancel_pending=True)



def test_shutdown_persists_cancellation_for_queued_execution():
    class ShutdownSupervisor:
        def __init__(self):
            self.started = Event()
            self.release = Event()
            self.cancelled_queued = []

        def run(self, execution_id, request):
            if execution_id == "shutdown-blocker":
                self.started.set()
                assert self.release.wait(timeout=3)
            return {"execution_id": execution_id}

        def cancel_queued(self, execution_id):
            self.cancelled_queued.append(execution_id)
            return True

    supervisor = ShutdownSupervisor()
    pool = KernelWorkerPool(supervisor, max_workers=1, max_pending=2)
    running = pool.submit("shutdown-blocker", _request("tenant-a"))
    assert supervisor.started.wait(timeout=2)
    queued = pool.submit("shutdown-queued", _request("tenant-b"))

    pool.shutdown(wait=False, cancel_pending=True)

    assert queued.cancelled()
    assert supervisor.cancelled_queued == ["shutdown-queued"]
    supervisor.release.set()
    assert running.result(timeout=2)["execution_id"] == "shutdown-blocker"
    pool.shutdown(wait=True)


def test_worker_pool_surfaces_failed_durable_queued_cancellation():
    class FailingCancellationSupervisor:
        def run(self, execution_id, request):
            return {"execution_id": execution_id}
        def cancel_queued(self, execution_id):
            return False

    supervisor = FailingCancellationSupervisor()
    pool = KernelWorkerPool(supervisor, max_workers=1, max_pending=2)
    blocker = Event()
    # Keep one worker occupied so the target Future remains queued.
    class Blocking(FailingCancellationSupervisor):
        def run(self, execution_id, request):
            if execution_id == "block":
                blocker.wait(timeout=2)
            return {"execution_id": execution_id}
    pool.shutdown(wait=True)
    pool = KernelWorkerPool(Blocking(), max_workers=1, max_pending=2)
    running = pool.submit("block", _request())
    queued = pool.submit("queued-failure", _request("tenant-b"))
    with pytest.raises(RuntimeError, match="durable execution state"):
        pool.cancel("queued-failure")
    assert queued.cancelled()
    blocker.set()
    running.result(timeout=2)
    pool.shutdown()


def test_worker_pool_snapshot_exposes_aggregate_overload_and_cancellation_metrics():
    supervisor = BlockingSupervisor()
    pool = KernelWorkerPool(
        supervisor, max_workers=1, max_pending=2, max_pending_per_tenant=1,
    )
    running = pool.submit("metrics-running", _request("tenant-a"))
    assert supervisor.started.wait(timeout=2)
    with pytest.raises(WorkerPoolFull):
        pool.submit("metrics-tenant-rejected", _request("tenant-a"))
    queued = pool.submit("metrics-queued", _request("tenant-b"))
    assert pool.cancel("metrics-queued") is True
    snapshot = pool.snapshot()
    assert snapshot["rejected_tenant"] == 1
    assert snapshot["cancellation_requests"] == 1
    assert snapshot["cancellations_confirmed"] == 1
    assert snapshot["cancellation_failures"] == 0
    supervisor.release.set()
    running.result(timeout=2)
    assert queued.cancelled()
    pool.shutdown()


def test_worker_pool_calls_running_supervisor_cancellation_without_pool_lock():
    class ReentrantCancellationSupervisor(BlockingSupervisor):
        pool = None

        def cancel(self, execution_id):
            # This read takes the pool lock. It must not be called from inside
            # the pool's cancellation critical section.
            assert self.pool.snapshot()["pending"] == 1
            self.release.set()
            return True

    supervisor = ReentrantCancellationSupervisor()
    pool = KernelWorkerPool(supervisor, max_workers=1, max_pending=1)
    supervisor.pool = pool
    future = pool.submit("reentrant-cancel", _request())
    assert supervisor.started.wait(timeout=2)
    assert pool.cancel("reentrant-cancel") is True
    assert future.result(timeout=2)["status"] == "succeeded"
    assert pool.snapshot()["cancellations_confirmed"] == 1
    pool.shutdown()


def test_worker_pool_missing_running_cancel_hook_fails_without_deadlock():
    supervisor = BlockingSupervisor()
    pool = KernelWorkerPool(supervisor, max_workers=1, max_pending=1)
    future = pool.submit("missing-cancel-hook", _request())
    assert supervisor.started.wait(timeout=2)
    assert pool.cancel("missing-cancel-hook") is False
    assert pool.snapshot()["cancellation_failures"] == 1
    supervisor.release.set()
    future.result(timeout=2)
    pool.shutdown()
