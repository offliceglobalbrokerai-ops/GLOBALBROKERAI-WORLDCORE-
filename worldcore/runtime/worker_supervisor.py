"""Bounded supervision for WORLDCORE worker processes.

The supervisor is deliberately pull-driven: the host calls check_workers()
from its own scheduler. This avoids hidden background threads and makes
lifecycle behavior deterministic in tests and local deployments.
"""

from __future__ import annotations

import logging
import threading
import time
from typing import Callable, Protocol

logger = logging.getLogger(__name__)


class ManagedWorker(Protocol):
    """Lifecycle surface required by the supervisor."""

    def start(self) -> None: ...

    def health(self) -> dict[str, str]: ...

    def shutdown(self, *, grace_period: float = 2.0) -> None: ...

    def is_alive(self) -> bool: ...


class WorkerSupervisor:
    """Manage bounded workers with capped restart attempts and backoff."""

    def __init__(
        self,
        *,
        max_workers: int = 4,
        max_restarts: int = 2,
        initial_restart_delay: float = 1.0,
        max_restart_delay: float = 30.0,
        clock: Callable[[], float] | None = None,
        worker_factory=None,
    ) -> None:
        if max_workers < 1:
            raise ValueError("max_workers must be at least 1")
        if max_restarts < 0:
            raise ValueError("max_restarts cannot be negative")
        if initial_restart_delay <= 0:
            raise ValueError("initial_restart_delay must be positive")
        if max_restart_delay < initial_restart_delay:
            raise ValueError("max_restart_delay cannot be less than initial_restart_delay")
        if worker_factory is None:
            from worldcore.runtime.worker_process import WorkerProcess

            worker_factory = WorkerProcess
        self._max_workers = max_workers
        self._max_restarts = max_restarts
        self._initial_restart_delay = float(initial_restart_delay)
        self._max_restart_delay = float(max_restart_delay)
        self._clock = clock or time.monotonic
        self._worker_factory = worker_factory
        self._workers: dict[str, ManagedWorker] = {}
        self._restart_attempts: dict[str, int] = {}
        self._next_restart_at: dict[str, float] = {}
        self._lock = threading.RLock()

    def start_worker(self, worker_id: str) -> ManagedWorker:
        """Create and start one worker, enforcing unique IDs and capacity."""
        if not isinstance(worker_id, str) or not worker_id.strip():
            raise ValueError("worker_id must be a non-empty string")
        with self._lock:
            if worker_id in self._workers:
                raise ValueError(f"worker already exists: {worker_id}")
            if len(self._workers) >= self._max_workers:
                raise RuntimeError("maximum worker capacity reached")
            worker = self._worker_factory()
            try:
                worker.start()
                worker.health()
            except Exception as startup_error:
                logger.warning("Worker %s startup failed: %s", worker_id, startup_error, exc_info=startup_error)
                try:
                    worker.shutdown(grace_period=0.5)
                except Exception as cleanup_error:
                    logger.warning("Worker %s cleanup failed: %s", worker_id, cleanup_error, exc_info=cleanup_error)
                raise
            self._workers[worker_id] = worker
            self._restart_attempts[worker_id] = 0
            self._next_restart_at.pop(worker_id, None)
            return worker

    def stop_worker(self, worker_id: str, *, grace_period: float = 2.0) -> bool:
        """Stop and remove a worker; return False when the ID is unknown."""
        with self._lock:
            worker = self._workers.get(worker_id)
            if worker is None:
                return False
            worker.shutdown(grace_period=grace_period)
            del self._workers[worker_id]
            self._restart_attempts.pop(worker_id, None)
            self._next_restart_at.pop(worker_id, None)
            return True

    def check_workers(self) -> dict[str, str]:
        """Check workers and attempt bounded, exponentially delayed restarts.

        The caller controls monitoring cadence by invoking this method.
        Values are healthy, restarted, restart_backoff, restart_failed, or
        restart_limit_reached. Backoff never sleeps; it is checked against the
        injected monotonic clock on each call.
        """
        results: dict[str, str] = {}
        with self._lock:
            now = self._clock()
            for worker_id, worker in tuple(self._workers.items()):
                if worker.is_alive():
                    try:
                        worker.health()
                        results[worker_id] = "healthy"
                        continue
                    except Exception as health_error:
                        logger.warning("Worker %s health check failed: %s", worker_id, health_error, exc_info=health_error)

                attempts = self._restart_attempts[worker_id]
                if attempts >= self._max_restarts:
                    results[worker_id] = "restart_limit_reached"
                    continue

                retry_at = self._next_restart_at.get(worker_id)
                if retry_at is not None and now < retry_at:
                    results[worker_id] = "restart_backoff"
                    continue

                self._restart_attempts[worker_id] = attempts + 1
                try:
                    worker.start()
                    worker.health()
                except Exception as restart_error:
                    logger.warning("Worker %s restart failed: %s", worker_id, restart_error, exc_info=restart_error)
                    delay = min(
                        self._initial_restart_delay * (2 ** attempts),
                        self._max_restart_delay,
                    )
                    self._next_restart_at[worker_id] = now + delay
                    results[worker_id] = "restart_failed"
                else:
                    self._next_restart_at.pop(worker_id, None)
                    results[worker_id] = "restarted"
        return results

    def health_all(self) -> dict[str, dict[str, str]]:
        """Return health responses for live workers; report failures explicitly."""
        results: dict[str, dict[str, str]] = {}
        with self._lock:
            for worker_id, worker in self._workers.items():
                if not worker.is_alive():
                    results[worker_id] = {"status": "stopped"}
                    continue
                try:
                    results[worker_id] = worker.health()
                except Exception as health_error:
                    logger.warning("Worker %s health query failed: %s", worker_id, health_error, exc_info=health_error)
                    results[worker_id] = {"status": "unhealthy"}
        return results

    def shutdown_all(self, *, grace_period: float = 2.0) -> dict[str, str]:
        """Attempt to stop every worker and return per-worker outcomes."""
        outcomes: dict[str, str] = {}
        with self._lock:
            for worker_id, worker in tuple(self._workers.items()):
                try:
                    worker.shutdown(grace_period=grace_period)
                except Exception as shutdown_error:
                    logger.warning("Worker %s shutdown failed: %s", worker_id, shutdown_error, exc_info=shutdown_error)
                    outcomes[worker_id] = "shutdown_failed"
                else:
                    outcomes[worker_id] = "stopped"
                finally:
                    self._workers.pop(worker_id, None)
                    self._restart_attempts.pop(worker_id, None)
                    self._next_restart_at.pop(worker_id, None)
        return outcomes

    def list_workers(self) -> tuple[str, ...]:
        """Return currently supervised worker IDs in start order."""
        with self._lock:
            return tuple(self._workers)

    def restart_attempts(self, worker_id: str) -> int:
        """Return the number of restart attempts consumed by a worker."""
        with self._lock:
            if worker_id not in self._workers:
                raise KeyError(f"unknown worker: {worker_id}")
            return self._restart_attempts[worker_id]

    def restart_delay_remaining(self, worker_id: str) -> float:
        """Return remaining restart backoff seconds, or zero when ready."""
        with self._lock:
            if worker_id not in self._workers:
                raise KeyError(f"unknown worker: {worker_id}")
            retry_at = self._next_restart_at.get(worker_id)
            if retry_at is None:
                return 0.0
            return max(0.0, retry_at - self._clock())
