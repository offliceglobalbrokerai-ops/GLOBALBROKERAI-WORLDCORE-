from threading import Event, Lock
import time

import pytest

from worldcore.ai.supervisor import TaskWorkerSupervisor


class QueueWorker:
    def __init__(self):
        self._lock = Lock()
        self.calls = 0

    def run_once(self):
        with self._lock:
            self.calls += 1
        return None


def test_supervisor_is_inert_until_explicit_start_and_stops_cleanly():
    worker = QueueWorker()
    supervisor = TaskWorkerSupervisor(worker, workers=2, poll_interval=0.01)

    assert supervisor.snapshot()["started"] is False
    assert worker.calls == 0

    supervisor.start()
    deadline = time.monotonic() + 2
    while worker.calls < 2 and time.monotonic() < deadline:
        time.sleep(0.005)

    assert supervisor.stop(timeout=2) is True
    snapshot = supervisor.snapshot()
    assert snapshot["started"] is True
    assert snapshot["stopping"] is True
    assert snapshot["alive"] == 0
    assert snapshot["idle_polls"] >= 2


def test_supervisor_rejects_restart_after_stop():
    supervisor = TaskWorkerSupervisor(QueueWorker(), poll_interval=0.01)
    assert supervisor.stop(timeout=0) is True
    with pytest.raises(RuntimeError, match="current state"):
        supervisor.start()


@pytest.mark.parametrize("workers", [0, -1, 65, True, 1.5])
def test_supervisor_rejects_invalid_worker_count(workers):
    with pytest.raises(ValueError, match="workers"):
        TaskWorkerSupervisor(QueueWorker(), workers=workers)


@pytest.mark.parametrize(
    "interval",
    [0, -1, float("inf"), float("nan"), True, 3601, 10**10000],
    ids=["zero", "negative-one", "infinity", "nan", "boolean", "over-limit", "huge-int"],
)
def test_supervisor_rejects_invalid_poll_interval(interval):
    with pytest.raises(ValueError, match="poll_interval"):
        TaskWorkerSupervisor(QueueWorker(), poll_interval=interval)


def test_supervisor_records_worker_errors_without_exposing_messages():
    class FailingWorker:
        def run_once(self):
            raise RuntimeError("sensitive provider detail")

    supervisor = TaskWorkerSupervisor(
        FailingWorker(), workers=1, poll_interval=0.01
    )
    supervisor.start()
    deadline = time.monotonic() + 2
    while supervisor.snapshot()["worker_errors"] == 0 and time.monotonic() < deadline:
        time.sleep(0.005)

    assert supervisor.stop(timeout=2) is True
    snapshot = supervisor.snapshot()
    assert snapshot["worker_errors"] >= 1
    assert snapshot["last_error"] == "RuntimeError"
    assert "sensitive" not in str(snapshot)



def test_supervisor_reports_task_outcomes_separately():
    class OutcomeWorker:
        def __init__(self):
            self.calls = 0

        def run_once(self):
            self.calls += 1
            if self.calls == 1:
                return {"status": "succeeded"}
            if self.calls == 2:
                return {"status": "failed"}
            return None

    supervisor = TaskWorkerSupervisor(
        OutcomeWorker(), workers=1, poll_interval=0.01
    )
    supervisor.start()
    deadline = time.monotonic() + 2
    while supervisor.snapshot()["processed"] < 2 and time.monotonic() < deadline:
        time.sleep(0.005)

    assert supervisor.stop(timeout=2) is True
    snapshot = supervisor.snapshot()
    assert snapshot["processed"] == 2
    assert snapshot["succeeded"] == 1
    assert snapshot["failed"] == 1



def test_supervisor_reports_incomplete_shutdown_until_worker_exits():
    started = Event()
    release = Event()

    class BlockingWorker:
        def run_once(self):
            started.set()
            release.wait(timeout=2)
            return None

    supervisor = TaskWorkerSupervisor(
        BlockingWorker(), workers=1, poll_interval=0.01
    )
    supervisor.start()
    assert started.wait(timeout=2)
    assert supervisor.stop(timeout=0) is False
    assert supervisor.snapshot()["alive"] == 1

    release.set()
    assert supervisor.stop(timeout=2) is True
    assert supervisor.snapshot()["alive"] == 0



def test_supervisor_handles_thread_start_failure_without_unjoinable_threads(monkeypatch):
    def fail_start(_thread):
        raise RuntimeError("thread resources unavailable")

    monkeypatch.setattr("worldcore.ai.supervisor.Thread.start", fail_start)
    supervisor = TaskWorkerSupervisor(QueueWorker(), workers=2)

    with pytest.raises(RuntimeError, match="resources unavailable"):
        supervisor.start()

    snapshot = supervisor.snapshot()
    assert snapshot["stopping"] is True
    assert snapshot["alive"] == 0
    assert supervisor.stop(timeout=0) is True
    with pytest.raises(RuntimeError, match="current state"):
        supervisor.start()



@pytest.mark.parametrize(
    "timeout",
    [-1, float("inf"), float("nan"), True, 86_401, 10**10000],
    ids=["negative-one", "infinity", "nan", "boolean", "over-limit", "huge-int"],
)
def test_supervisor_rejects_invalid_shutdown_timeout(timeout):
    supervisor = TaskWorkerSupervisor(QueueWorker())
    with pytest.raises(ValueError, match="timeout"):
        supervisor.stop(timeout=timeout)



def test_supervisor_clears_consecutive_errors_after_successful_poll():
    recovered = Event()

    class RecoveringWorker:
        def __init__(self):
            self.calls = 0

        def run_once(self):
            self.calls += 1
            if self.calls == 1:
                raise RuntimeError("temporary provider failure")
            recovered.set()
            return None

    supervisor = TaskWorkerSupervisor(
        RecoveringWorker(), workers=1, poll_interval=0.01
    )
    supervisor.start()
    try:
        assert recovered.wait(timeout=2)
        deadline = time.monotonic() + 2
        while (
            supervisor.snapshot()["consecutive_errors"] != 0
            and time.monotonic() < deadline
        ):
            time.sleep(0.005)
        snapshot = supervisor.snapshot()
        assert snapshot["worker_errors"] == 1
        assert snapshot["consecutive_errors"] == 0
    finally:
        assert supervisor.stop(timeout=2) is True



def test_supervisor_counts_retries_and_terminal_outcomes():
    completed = Event()
    outcomes = iter([
        {"status": "queued", "error": "ProviderUnavailable"},
        {"status": "failed", "error": "TaskCancelled"},
        {"status": "failed", "error": "NoProviderConfigured"},
    ])

    class OutcomeWorker:
        def run_once(self):
            try:
                result = next(outcomes)
            except StopIteration:
                return None
            if result["status"] == "failed" and result["error"] == "NoProviderConfigured":
                completed.set()
            return result

    supervisor = TaskWorkerSupervisor(
        OutcomeWorker(), workers=1, poll_interval=0.01
    )
    supervisor.start()
    try:
        assert completed.wait(timeout=2)
        deadline = time.monotonic() + 2
        while (
            supervisor.snapshot()["dead_lettered"] != 1
            and time.monotonic() < deadline
        ):
            time.sleep(0.005)
        snapshot = supervisor.snapshot()
        assert snapshot["retried"] == 1
        assert snapshot["cancelled"] == 1
        assert snapshot["dead_lettered"] == 1
        assert snapshot["failed"] == 2
    finally:
        assert supervisor.stop(timeout=2) is True
