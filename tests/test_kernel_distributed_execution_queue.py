import pytest

from worldcore.kernel.distributed_execution_queue import (
    DistributedExecutionQueue, DistributedQueueError, LeaseLostError,
)


class Clock:
    def __init__(self):
        self.now = 100.0

    def __call__(self):
        return self.now


def test_enqueue_is_idempotent_and_rejects_changed_payload(tmp_path):
    queue = DistributedExecutionQueue(tmp_path / "queue.db")
    first = queue.enqueue(task_id="task-1", tenant_id="tenant-1",
                          task_type="benchmark", payload={"x": 1})
    second = queue.enqueue(task_id="task-1", tenant_id="tenant-1",
                           task_type="benchmark", payload={"x": 1})
    assert first["payload_sha256"] == second["payload_sha256"]
    with pytest.raises(DistributedQueueError, match="different"):
        queue.enqueue(task_id="task-1", tenant_id="tenant-1",
                      task_type="benchmark", payload={"x": 2})


def test_claim_heartbeat_and_completion_require_current_lease(tmp_path):
    clock = Clock()
    queue = DistributedExecutionQueue(tmp_path / "queue.db", clock=clock)
    queue.enqueue(task_id="task-1", tenant_id="tenant-1",
                  task_type="benchmark", payload={"case": 1})
    claimed = queue.claim(worker_id="worker-a", lease_seconds=10)
    assert claimed["status"] == "running"
    assert queue.heartbeat("task-1", worker_id="worker-a",
                           lease_token=claimed["lease_token"], lease_seconds=20) == 120
    completed = queue.complete("task-1", worker_id="worker-a",
                               lease_token=claimed["lease_token"], result={"ok": True})
    assert completed["status"] == "succeeded"
    with pytest.raises(LeaseLostError):
        queue.complete("task-1", worker_id="worker-a",
                       lease_token=claimed["lease_token"], result={"ok": True})


def test_expired_lease_is_reclaimed_with_new_token(tmp_path):
    clock = Clock()
    queue = DistributedExecutionQueue(tmp_path / "queue.db", clock=clock)
    queue.enqueue(task_id="task-1", tenant_id="tenant-1",
                  task_type="benchmark", payload={})
    first = queue.claim(worker_id="worker-a", lease_seconds=5)
    clock.now += 6
    second = queue.claim(worker_id="worker-b", lease_seconds=5)
    assert second["worker_id"] == "worker-b"
    assert second["lease_token"] != first["lease_token"]
    with pytest.raises(LeaseLostError):
        queue.complete("task-1", worker_id="worker-a",
                       lease_token=first["lease_token"], result={})


def test_failed_task_retries_then_stops_at_attempt_limit(tmp_path):
    queue = DistributedExecutionQueue(tmp_path / "queue.db")
    queue.enqueue(task_id="task-1", tenant_id="tenant-1",
                  task_type="benchmark", payload={}, max_attempts=2)
    first = queue.claim(worker_id="worker-a")
    retry = queue.fail("task-1", worker_id="worker-a",
                       lease_token=first["lease_token"], error_code="temporary")
    assert retry["status"] == "queued"
    second = queue.claim(worker_id="worker-b")
    final = queue.fail("task-1", worker_id="worker-b",
                       lease_token=second["lease_token"], error_code="temporary")
    assert final["status"] == "failed"
    assert queue.snapshot()["failed"] == 1


def test_payload_size_is_bounded(tmp_path):
    queue = DistributedExecutionQueue(tmp_path / "queue.db", max_payload_bytes=10)
    with pytest.raises(DistributedQueueError, match="byte limit"):
        queue.enqueue(task_id="task-1", tenant_id="tenant-1",
                      task_type="benchmark", payload={"long": "value"})
