"""Tests for the spawned WORLDCORE worker process transport."""

from __future__ import annotations

import pytest

from worldcore.runtime.worker_process import WorkerProcess, WorkerProcessError


def test_worker_starts_reports_health_and_shuts_down() -> None:
    worker = WorkerProcess(request_timeout=5.0)
    try:
        worker.start()
        assert worker.is_alive()
        assert worker.pid is not None
        assert worker.health() == {"status": "ready"}
    finally:
        worker.shutdown()
    assert not worker.is_alive()


def test_worker_start_is_idempotent() -> None:
    worker = WorkerProcess(request_timeout=5.0)
    try:
        worker.start()
        first_pid = worker.pid
        worker.start()
        assert worker.pid == first_pid
    finally:
        worker.shutdown()


def test_worker_rejects_non_positive_timeout() -> None:
    with pytest.raises(ValueError, match="request_timeout"):
        WorkerProcess(request_timeout=0)


def test_worker_shutdown_rejects_negative_grace_period() -> None:
    worker = WorkerProcess()
    with pytest.raises(ValueError, match="grace_period"):
        worker.shutdown(grace_period=-1)


def test_worker_rpc_fails_when_not_started() -> None:
    worker = WorkerProcess()
    with pytest.raises(WorkerProcessError, match="not running"):
        worker.health()
