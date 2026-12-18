"""Bounded kernel worker pool tests."""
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
    first = pool.submit("execution-1", object())
    assert supervisor.started.wait(timeout=2)
    with pytest.raises(WorkerPoolFull):
        pool.submit("execution-2", object())
    supervisor.release.set()
    assert first.result(timeout=2)["status"] == "succeeded"
    second = pool.submit("execution-2", object())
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
    first = pool.submit("parallel-1", object())
    second = pool.submit("parallel-2", object())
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
    future = pool.submit("execution-cancel", object())
    assert supervisor.started.wait(timeout=2)
    assert pool.cancel("execution-cancel") is True
    assert future.result(timeout=2)["status"] == "cancelled"
    assert pool.cancel("execution-cancel") is False
    pool.shutdown()


def test_worker_pool_cancels_queued_future_and_releases_capacity():
    supervisor = BlockingSupervisor()
    pool = KernelWorkerPool(supervisor, max_workers=1, max_pending=2)
    running = pool.submit("running", object())
    assert supervisor.started.wait(timeout=2)
    queued = pool.submit("queued", object())
    assert pool.cancel("queued") is True
    assert queued.cancelled()
    replacement = pool.submit("replacement", object())
    supervisor.release.set()
    assert running.result(timeout=2)["status"] == "succeeded"
    assert replacement.result(timeout=2)["status"] == "succeeded"
    pool.shutdown()
