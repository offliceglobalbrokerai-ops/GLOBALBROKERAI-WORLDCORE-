"""Tests for bounded WORLDCORE worker supervision."""

from __future__ import annotations

import pytest

from worldcore.runtime.worker_supervisor import WorkerSupervisor


class FakeWorker:
    def __init__(self, *, fail_start: bool = False) -> None:
        self.alive = False
        self.fail_start = fail_start
        self.starts = 0
        self.stops = 0

    def start(self) -> None:
        self.starts += 1
        if self.fail_start:
            raise RuntimeError("start failed")
        self.alive = True

    def health(self) -> dict[str, str]:
        if not self.alive:
            raise RuntimeError("worker is down")
        return {"status": "ready"}

    def shutdown(self, *, grace_period: float = 2.0) -> None:
        self.stops += 1
        self.alive = False

    def is_alive(self) -> bool:
        return self.alive


def test_supervisor_starts_checks_and_stops_worker() -> None:
    created: list[FakeWorker] = []
    supervisor = WorkerSupervisor(worker_factory=lambda: created.append(FakeWorker()) or created[-1])
    worker = supervisor.start_worker("api")
    assert worker.is_alive()
    assert supervisor.list_workers() == ("api",)
    assert supervisor.check_workers() == {"api": "healthy"}
    assert supervisor.health_all() == {"api": {"status": "ready"}}
    assert supervisor.stop_worker("api")
    assert not supervisor.stop_worker("api")
    assert supervisor.list_workers() == ()


def test_supervisor_enforces_unique_ids_and_capacity() -> None:
    supervisor = WorkerSupervisor(max_workers=1, worker_factory=FakeWorker)
    supervisor.start_worker("one")
    with pytest.raises(ValueError, match="already exists"):
        supervisor.start_worker("one")
    with pytest.raises(RuntimeError, match="capacity"):
        supervisor.start_worker("two")
    supervisor.shutdown_all()


def test_supervisor_restarts_dead_worker_with_a_cap() -> None:
    created: list[FakeWorker] = []

    def factory() -> FakeWorker:
        worker = FakeWorker()
        created.append(worker)
        return worker

    supervisor = WorkerSupervisor(max_restarts=1, worker_factory=factory)
    worker = supervisor.start_worker("worker-a")
    worker.alive = False

    assert supervisor.check_workers() == {"worker-a": "restarted"}
    assert supervisor.restart_attempts("worker-a") == 1
    worker.alive = False
    assert supervisor.check_workers() == {"worker-a": "restart_limit_reached"}
    assert len(created) == 1


def test_supervisor_reports_failed_restart_then_respects_limit() -> None:
    instances: list[FakeWorker] = []

    def factory() -> FakeWorker:
        worker = FakeWorker()
        instances.append(worker)
        return worker

    supervisor = WorkerSupervisor(max_restarts=1, worker_factory=factory)
    worker = supervisor.start_worker("worker-b")
    worker.alive = False
    worker.fail_start = True
    assert supervisor.check_workers() == {"worker-b": "restart_failed"}
    assert supervisor.check_workers() == {"worker-b": "restart_limit_reached"}


def test_supervisor_cleans_up_if_initial_start_fails() -> None:
    created: list[FakeWorker] = []

    def factory() -> FakeWorker:
        worker = FakeWorker(fail_start=True)
        created.append(worker)
        return worker

    supervisor = WorkerSupervisor(worker_factory=factory)
    with pytest.raises(RuntimeError, match="start failed"):
        supervisor.start_worker("broken")
    assert supervisor.list_workers() == ()
    assert created[0].stops == 1


def test_supervisor_validates_limits_and_ids() -> None:
    with pytest.raises(ValueError, match="max_workers"):
        WorkerSupervisor(max_workers=0)
    with pytest.raises(ValueError, match="max_restarts"):
        WorkerSupervisor(max_restarts=-1)
    supervisor = WorkerSupervisor()
    with pytest.raises(ValueError, match="worker_id"):
        supervisor.start_worker(" ")
