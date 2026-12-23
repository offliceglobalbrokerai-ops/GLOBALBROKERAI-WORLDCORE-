"""Explicit local lifecycle supervisor for a bounded set of AI task workers."""

from __future__ import annotations

import math
from threading import Event, Lock, Thread
from time import monotonic
from typing import Any

from worldcore.ai.worker import TaskWorker


def _is_finite_number(value: int | float) -> bool:
    try:
        return math.isfinite(float(value))
    except (OverflowError, ValueError):
        return False


class TaskWorkerSupervisor:
    """Run a fixed number of workers with explicit, observable lifecycle.

    Construction is inert. Call start() to create threads and stop() to request
    shutdown. Workers share the atomic SQLite claim boundary and never create
    an unbounded in-memory task queue.
    """

    def __init__(
        self,
        worker: TaskWorker,
        *,
        workers: int = 1,
        poll_interval: float = 2.0,
    ) -> None:
        if isinstance(workers, bool) or not isinstance(workers, int) or not 1 <= workers <= 64:
            raise ValueError("workers must be an integer between 1 and 64")
        if (
            isinstance(poll_interval, bool)
            or not isinstance(poll_interval, (int, float))
            or not _is_finite_number(poll_interval)
            or poll_interval <= 0
            or poll_interval > 3600
        ):
            raise ValueError("poll_interval must be finite and between 0 and 3600 seconds")
        self.worker = worker
        self.workers = workers
        self.poll_interval = float(poll_interval)
        self._stop = Event()
        self._lock = Lock()
        self._threads: list[Thread] = []
        self._started = False
        self._stopped = False
        self._processed = 0
        self._succeeded = 0
        self._failed = 0
        self._retried = 0
        self._cancelled = 0
        self._dead_lettered = 0
        self._idle_polls = 0
        self._worker_errors = 0
        self._consecutive_errors = 0
        self._last_error: str | None = None

    def start(self) -> None:
        """Start the configured worker threads exactly once."""
        with self._lock:
            if self._started or self._stopped:
                raise RuntimeError("worker supervisor cannot be started in its current state")
            self._started = True
            self._threads = [
                Thread(
                    target=self._run,
                    name=f"worldcore-task-worker-{index + 1}",
                    daemon=False,
                )
                for index in range(self.workers)
            ]
            try:
                for thread in self._threads:
                    thread.start()
            except BaseException:
                self._stopped = True
                self._stop.set()
                self._threads = [
                    thread for thread in self._threads if thread.ident is not None
                ]
                raise

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                result = self.worker.run_once()
                with self._lock:
                    if result is None:
                        self._idle_polls += 1
                    else:
                        self._processed += 1
                        if result.get("status") == "succeeded":
                            self._succeeded += 1
                        elif result.get("status") == "failed":
                            self._failed += 1
                            if result.get("error") == "TaskCancelled":
                                self._cancelled += 1
                            else:
                                self._dead_lettered += 1
                        elif result.get("status") == "queued" and result.get("error"):
                            self._retried += 1
                        self._consecutive_errors = 0
            except Exception as exc:
                with self._lock:
                    self._worker_errors += 1
                    self._consecutive_errors += 1
                    self._last_error = type(exc).__name__
            self._stop.wait(self.poll_interval)

    def stop(self, *, timeout: float | None = None) -> bool:
        """Request stop and join threads; return False if timeout expires."""
        if timeout is not None and (
            isinstance(timeout, bool)
            or not isinstance(timeout, (int, float))
            or not _is_finite_number(timeout)
            or timeout < 0
            or timeout > 86_400
        ):
            raise ValueError("timeout must be finite and between 0 and 86400 seconds")
        with self._lock:
            self._stopped = True
            self._stop.set()
            threads = tuple(self._threads)
        deadline = None if timeout is None else monotonic() + timeout
        for thread in threads:
            remaining = None if deadline is None else max(0.0, deadline - monotonic())
            thread.join(timeout=remaining)
        return all(not thread.is_alive() for thread in threads)

    def snapshot(self) -> dict[str, Any]:
        """Expose counts and lifecycle only; never expose prompts or results."""
        with self._lock:
            threads = tuple(self._threads)
            return {
                "workers": self.workers,
                "started": self._started,
                "stopping": self._stop.is_set(),
                "alive": sum(thread.is_alive() for thread in threads),
                "processed": self._processed,
                "succeeded": self._succeeded,
                "failed": self._failed,
                "retried": self._retried,
                "cancelled": self._cancelled,
                "dead_lettered": self._dead_lettered,
                "idle_polls": self._idle_polls,
                "worker_errors": self._worker_errors,
                "consecutive_errors": self._consecutive_errors,
                "last_error": self._last_error,
            }
