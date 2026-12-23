"""SQLite execution-state concurrency regression tests."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest

from worldcore.kernel.store import KernelStore


def test_idempotent_execution_create_across_store_instances(tmp_path):
    database = tmp_path / "shared.sqlite3"
    first = KernelStore(database)
    second = KernelStore(database)

    barrier = Barrier(2)

    def create(store, timestamp):
        barrier.wait()
        return store.create_execution(
            "exec-race", "tenant.a", "module.a", "a" * 64, timestamp
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(
            lambda item: create(*item),
            ((first, "2026-01-01T00:00:00Z"), (second, "2026-01-01T00:00:01Z")),
        ))

    assert outcomes.count(True) == 1
    assert outcomes.count(False) == 1


def test_execution_compare_and_set_across_store_instances(tmp_path):
    database = tmp_path / "shared.sqlite3"
    first = KernelStore(database)
    second = KernelStore(database)
    first.create_execution(
        "exec-cas", "tenant.a", "module.a", "b" * 64, "2026-01-01T00:00:00Z"
    )

    barrier = Barrier(2)

    def transition(store, timestamp):
        barrier.wait()
        return store.transition_execution(
            "exec-cas", "queued", "running", timestamp
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(
            lambda item: transition(*item),
            ((first, "2026-01-01T00:00:01Z"), (second, "2026-01-01T00:00:02Z")),
        ))

    assert outcomes.count(True) == 1
    assert outcomes.count(False) == 1
    assert first.get_execution("exec-cas")["status"] == "running"


def test_recovery_serializes_with_execution_transitions(tmp_path):
    database = tmp_path / "shared.sqlite3"
    first = KernelStore(database)
    second = KernelStore(database)
    first.create_execution(
        "exec-recovery", "tenant.a", "module.a", "c" * 64, "2026-01-01T00:00:00Z"
    )

    assert first.transition_execution(
        "exec-recovery", "queued", "running", "2026-01-01T00:00:01Z"
    )
    assert second.recover_interrupted_executions("2026-01-01T00:00:02Z") == 1
    assert first.get_execution("exec-recovery")["status"] == "interrupted"


def test_execution_recovery_requires_exclusive_process_lock(tmp_path):
    store = KernelStore(tmp_path / "recovery-lock.sqlite3")
    with store.exclusive_recovery_lock():
        second_store = KernelStore(tmp_path / "recovery-lock.sqlite3")
        import pytest
        with pytest.raises(RuntimeError, match="recovery lock"):
            with second_store.exclusive_recovery_lock():
                pass



def test_execution_timing_metrics_measure_queue_wait_and_runtime(tmp_path):
    store = KernelStore(tmp_path / "timing.sqlite3")
    store.create_execution(
        "timed-exec", "tenant.a", "module.a", "d" * 64,
        "2026-01-01T00:00:00Z",
    )
    assert store.claim_execution(
        "timed-exec", "worker-a", "2026-01-01T00:00:10Z",
        "2026-01-01T00:01:10Z",
    )
    assert store.transition_execution_owned(
        "timed-exec", "worker-a", "running", "succeeded",
        "2026-01-01T00:00:30Z", result={"ok": True},
    )
    metrics = store.execution_timing_metrics()
    assert metrics["queue_wait_samples"] == 1
    assert metrics["average_queue_wait_seconds"] == pytest.approx(10.0)
    assert metrics["execution_samples"] == 1
    assert metrics["average_execution_seconds"] == pytest.approx(20.0)
