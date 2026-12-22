"""Logical 32x32 worker fabric with bounded local execution.

The 1,024 lanes are scheduling identities, not OS processes or reserved CPU cores.
Only max_workers Python threads execute at once; excess work is rejected.
"""

from __future__ import annotations

import os
from concurrent.futures import Future, ThreadPoolExecutor
from threading import BoundedSemaphore, RLock
from typing import Any, Callable, TypeVar

T = TypeVar("T")
FABRIC_GROUPS = 32
LANES_PER_GROUP = 32
LOGICAL_LANES = FABRIC_GROUPS * LANES_PER_GROUP


class FabricFull(RuntimeError):
    """Raised when all bounded execution and queue slots are occupied."""


class FabricClosed(RuntimeError):
    """Raised when work is submitted after shutdown begins."""


def plan_worker_capacity(
    *,
    available_memory_bytes: int,
    cpu_count: int | None = None,
    reserve_memory_bytes: int = 512 * 1024 * 1024,
    memory_per_worker_bytes: int = 192 * 1024 * 1024,
    hard_limit: int = 32,
) -> int:
    """Calculate a conservative thread limit from available RAM and CPU count."""
    values = (available_memory_bytes, reserve_memory_bytes, memory_per_worker_bytes, hard_limit)
    if any(isinstance(value, bool) or not isinstance(value, int) for value in values):
        raise ValueError("capacity inputs must be integers")
    if available_memory_bytes < 0 or reserve_memory_bytes < 0:
        raise ValueError("memory values cannot be negative")
    if memory_per_worker_bytes <= 0 or hard_limit <= 0:
        raise ValueError("per-worker memory and hard_limit must be positive")
    cpus = os.cpu_count() if cpu_count is None else cpu_count
    if isinstance(cpus, bool) or not isinstance(cpus, int) or cpus <= 0:
        raise ValueError("cpu_count must be a positive integer")
    memory_budget = max(0, available_memory_bytes - reserve_memory_bytes)
    memory_workers = memory_budget // memory_per_worker_bytes
    return max(1, min(cpus, hard_limit, memory_workers))


class VirtualComputeFabric:
    """Map tasks to 1,024 logical lanes using a bounded local thread pool.

    submit accepts trusted in-process callables only. This is not a plugin
    sandbox, process-isolation boundary, distributed executor, or model replica
    manager. Heavy inference should normally use one shared local model server.
    """

    def __init__(
        self,
        *,
        max_workers: int,
        max_queued: int = 32,
        thread_name_prefix: str = "worldcore-compute",
    ) -> None:
        for name, value in (("max_workers", max_workers), ("max_queued", max_queued)):
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                raise ValueError(f"{name} must be a positive integer")
        self.max_workers = max_workers
        self.max_queued = max_queued
        self.max_in_flight = max_workers + max_queued
        self._slots = BoundedSemaphore(self.max_in_flight)
        self._lock = RLock()
        self._closed = False
        self._futures: set[Future[Any]] = set()
        self._executor = ThreadPoolExecutor(
            max_workers=max_workers, thread_name_prefix=thread_name_prefix
        )

    @staticmethod
    def lane_for(sequence: int) -> str:
        """Return a stable lane ID for a non-negative task sequence number."""
        if isinstance(sequence, bool) or not isinstance(sequence, int) or sequence < 0:
            raise ValueError("sequence must be a non-negative integer")
        group, lane = divmod(sequence % LOGICAL_LANES, LANES_PER_GROUP)
        return f"g{group:02d}-s{lane:02d}"

    def submit(self, function: Callable[..., T], /, *args: Any, **kwargs: Any) -> Future[T]:
        """Submit trusted work if a bounded in-flight slot is available."""
        if not callable(function):
            raise TypeError("function must be callable")
        with self._lock:
            if self._closed:
                raise FabricClosed("compute fabric is shut down")
            if not self._slots.acquire(blocking=False):
                raise FabricFull("compute fabric reached its in-flight limit")
            try:
                future = self._executor.submit(function, *args, **kwargs)
            except BaseException:
                self._slots.release()
                raise
            self._futures.add(future)
            future.add_done_callback(self._completed)
            return future

    def _completed(self, future: Future[Any]) -> None:
        with self._lock:
            self._futures.discard(future)
            self._slots.release()

    def snapshot(self) -> dict[str, int | bool]:
        """Return a point-in-time capacity snapshot without exposing task data."""
        with self._lock:
            running = sum(future.running() for future in self._futures)
            in_flight = len(self._futures)
            return {
                "logical_groups": FABRIC_GROUPS,
                "lanes_per_group": LANES_PER_GROUP,
                "logical_lanes": LOGICAL_LANES,
                "max_workers": self.max_workers,
                "max_queued": self.max_queued,
                "max_in_flight": self.max_in_flight,
                "in_flight": in_flight,
                "running": running,
                "queued": max(0, in_flight - running),
                "closed": self._closed,
            }

    def shutdown(self, *, wait: bool = True, cancel_futures: bool = False) -> None:
        """Stop accepting work and optionally cancel tasks that have not started."""
        with self._lock:
            if self._closed:
                return
            self._closed = True
        self._executor.shutdown(wait=wait, cancel_futures=cancel_futures)
