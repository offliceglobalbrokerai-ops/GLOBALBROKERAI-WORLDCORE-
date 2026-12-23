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
    WorkerPoolPaused,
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


def test_worker_pool_actor_submission_uses_authorized_supervisor_path():
    class ActorAwareSupervisor:
        def run(self, execution_id, request):
            raise AssertionError("internal execution path must not be used")

        def run_for_actor(self, execution_id, request, *, actor_id):
            assert actor_id == "user.authenticated"
            return {
                "execution_id": execution_id,
                "tenant_id": request.tenant_id,
                "actor_id": actor_id,
                "status": "succeeded",
            }

    pool = KernelWorkerPool(ActorAwareSupervisor(), max_workers=1, max_pending=1)
    result = pool.submit_for_actor(
        "actor-execution", _request("tenant-a"), actor_id="user.authenticated"
    ).result(timeout=2)
    assert result["status"] == "succeeded"
    assert result["actor_id"] == "user.authenticated"
    pool.shutdown()


def test_worker_pool_actor_submission_fails_closed_without_secure_runner():
    pool = KernelWorkerPool(BlockingSupervisor(), max_workers=1, max_pending=1)
    with pytest.raises(PermissionError, match="tenant-authorized execution"):
        pool.submit_for_actor(
            "actor-execution-missing", _request(), actor_id="user.authenticated"
        )
    pool.shutdown()


class TenantControlRequest:
    def __init__(self, tenant_id, module_id="module.alpha"):
        self.tenant_id = tenant_id
        self.module_id = module_id


class TenantControlSupervisor:
    def __init__(self):
        self.started = Event()
        self.cancelled = Event()

    def run(self, execution_id, request):
        self.started.set()
        self.cancelled.wait(timeout=3)
        return {"execution_id": execution_id, "status": "cancelled"}

    def cancel_internal(self, execution_id):
        self.cancelled.set()
        return True


def test_worker_pool_exposes_only_tenant_scoped_control_context():
    supervisor = TenantControlSupervisor()
    pool = KernelWorkerPool(supervisor, max_workers=1, max_pending=2)
    future = pool.submit(
        "tenant-control-exec", TenantControlRequest("tenant-a", "module.alpha")
    )
    assert supervisor.started.wait(timeout=2)

    context = pool.task_context("tenant-control-exec")
    assert context == {
        "execution_id": "tenant-control-exec",
        "tenant_id": "tenant-a",
        "module_id": "module.alpha",
        "state": "running",
    }
    assert pool.task_context("missing") is None
    assert pool.tenant_snapshot("tenant-a")["running"] == 1
    assert pool.tenant_snapshot("tenant-b")["pending"] == 0
    assert pool.cancel_for_tenant("tenant-control-exec", tenant_id="tenant-b") is False
    assert pool.cancel_for_tenant("tenant-control-exec", tenant_id="tenant-a") is True
    assert future.result(timeout=2)["status"] == "cancelled"
    pool.shutdown()


def test_worker_pool_control_context_does_not_expose_unscoped_module_data():
    supervisor = BlockingSupervisor()
    pool = KernelWorkerPool(supervisor, max_workers=1, max_pending=1)
    future = pool.submit("legacy-request", _request("tenant-a"))
    assert supervisor.started.wait(timeout=2)
    context = pool.task_context("legacy-request")
    assert context is not None
    assert context["tenant_id"] == "tenant-a"
    assert context["module_id"] is None
    supervisor.release.set()
    assert future.result(timeout=2)["status"] == "succeeded"
    pool.shutdown()



def test_worker_pool_pause_blocks_new_work_without_affecting_other_tenants():
    supervisor = BlockingSupervisor()
    pool = KernelWorkerPool(supervisor, max_workers=1, max_pending=3)
    running = pool.submit("pause-running", _request("tenant-a"))
    assert supervisor.started.wait(timeout=2)
    queued = pool.submit("pause-queued", _request("tenant-b"))

    pool.set_accepting(False, tenant_id="tenant-a")
    snapshot = pool.snapshot()
    assert snapshot["accepting"] is False
    assert snapshot["pending"] == 2
    assert snapshot["running"] == 1
    assert snapshot["queued"] == 1
    assert pool.tenant_snapshot("tenant-b")["accepting"] is True
    assert pool.tenant_snapshot("tenant-a")["accepting"] is False
    with pytest.raises(WorkerPoolPaused):
        pool.submit("pause-rejected", _request("tenant-a"))
    other_tenant_task = pool.submit("pause-other-tenant", _request("tenant-b"))
    assert pool.tenant_snapshot("tenant-b")["pending"] == 2

    supervisor.release.set()
    assert running.result(timeout=2)["status"] == "succeeded"
    assert queued.result(timeout=2)["status"] == "succeeded"
    assert other_tenant_task.result(timeout=2)["status"] == "succeeded"
    pool.set_accepting(True, tenant_id="tenant-a")
    assert pool.snapshot()["accepting"] is True
    assert pool.tenant_snapshot("tenant-a")["accepting"] is True
    resumed = pool.submit("pause-resumed", _request("tenant-a"))
    assert resumed.result(timeout=2)["status"] == "succeeded"
    pool.shutdown()


def test_worker_pool_cannot_resume_after_shutdown():
    from worldcore.kernel.worker_pool import WorkerPoolClosed

    pool = KernelWorkerPool(BlockingSupervisor(), max_workers=1, max_pending=1)
    pool.shutdown()
    with pytest.raises(WorkerPoolClosed):
        pool.set_accepting(True, tenant_id="tenant-a")
    assert pool.snapshot()["accepting"] is False
