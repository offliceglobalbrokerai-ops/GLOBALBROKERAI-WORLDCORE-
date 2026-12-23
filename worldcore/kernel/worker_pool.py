"""Bounded in-process dispatch pool for durable kernel executions.

Plugin code is never run by this pool. Each task enters ExecutionSupervisor,
which delegates execution to the configured external sandbox launcher.
"""
from __future__ import annotations

from concurrent.futures import Future, ThreadPoolExecutor
from threading import BoundedSemaphore, Lock
from typing import Any

from worldcore.kernel.execution import ExecutionRequest


class WorkerPoolFull(RuntimeError):
    """Raised when all worker and queue slots are occupied."""


class WorkerPoolClosed(RuntimeError):
    """Raised when submitting to a shut down worker pool."""


class KernelWorkerPool:
    """Bounded parallel dispatcher around the durable execution supervisor.

    max_pending is the total number of running plus queued tasks. Queued work
    is cancelled through Future; running external processes use the supervisor's
    execution-ID process-control channel.
    """

    def __init__(
        self, supervisor: Any, *, max_workers: int = 4, max_pending: int = 16,
        thread_name_prefix: str = "worldcore-worker",
        max_pending_per_tenant: int | None = None,
    ) -> None:
        for name, value in (("max_workers", max_workers), ("max_pending", max_pending)):
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                raise ValueError(f"{name} must be a positive integer")
        if max_pending < max_workers:
            raise ValueError("max_pending must be greater than or equal to max_workers")
        if max_pending_per_tenant is None:
            max_pending_per_tenant = max_pending
        if (isinstance(max_pending_per_tenant, bool)
                or not isinstance(max_pending_per_tenant, int)
                or max_pending_per_tenant <= 0
                or max_pending_per_tenant > max_pending):
            raise ValueError(
                "max_pending_per_tenant must be a positive integer no greater than max_pending"
            )
        self.supervisor = supervisor
        self.max_workers = max_workers
        self.max_pending = max_pending
        self.max_pending_per_tenant = max_pending_per_tenant
        self._slots = BoundedSemaphore(max_pending)
        self._executor = ThreadPoolExecutor(
            max_workers=max_workers, thread_name_prefix=thread_name_prefix
        )
        self._lock = Lock()
        self._closed = False
        self._futures: dict[str, Future] = {}
        self._future_tenants: dict[str, str] = {}
        self._tenant_pending: dict[str, int] = {}

    def submit(self, execution_id: str, request: ExecutionRequest) -> Future:
        """Queue trusted internal work; API callers must use submit_for_actor."""
        return self._submit(execution_id, request, self.supervisor.run)

    def submit_for_actor(
        self, execution_id: str, request: ExecutionRequest, *, actor_id: str,
    ) -> Future:
        """Queue work through the supervisor's authenticated tenant boundary."""
        runner = getattr(self.supervisor, "run_for_actor", None)
        if not callable(runner):
            raise PermissionError("tenant-authorized execution is not available")
        return self._submit(
            execution_id, request,
            lambda task_id, task: runner(task_id, task, actor_id=actor_id),
        )

    def _submit(self, execution_id: str, request: ExecutionRequest, runner: Any) -> Future:
        """Queue one durable execution, rejecting overload instead of growing unbounded."""
        if (
            not isinstance(execution_id, str)
            or not execution_id.strip()
            or execution_id != execution_id.strip()
            or len(execution_id) > 128
        ):
            raise ValueError("execution_id must be a non-empty string of at most 128 characters")
        with self._lock:
            if self._closed:
                raise WorkerPoolClosed("worker pool is shut down")
            if execution_id in self._futures:
                raise ValueError("execution_id is already submitted to this worker pool")
            tenant_id = getattr(request, "tenant_id", None)
            if (
                not isinstance(tenant_id, str)
                or not tenant_id.strip()
                or tenant_id != tenant_id.strip()
                or len(tenant_id) > 128
            ):
                raise ValueError(
                    "request tenant_id must be a non-empty string of at most 128 characters"
                )
            tenant_pending = self._tenant_pending.get(tenant_id, 0)
            if tenant_pending >= self.max_pending_per_tenant:
                raise WorkerPoolFull("tenant worker-pool capacity reached")
            if not self._slots.acquire(blocking=False):
                raise WorkerPoolFull("worker pool capacity reached")
            try:
                future = self._executor.submit(runner, execution_id, request)
            except BaseException:
                self._slots.release()
                raise
            self._futures[execution_id] = future
            self._future_tenants[execution_id] = tenant_id
            self._tenant_pending[tenant_id] = tenant_pending + 1

            def finished(done: Future) -> None:
                with self._lock:
                    self._futures.pop(execution_id, None)
                    completed_tenant = self._future_tenants.pop(execution_id, None)
                    if completed_tenant is not None:
                        remaining = self._tenant_pending.get(completed_tenant, 1) - 1
                        if remaining > 0:
                            self._tenant_pending[completed_tenant] = remaining
                        else:
                            self._tenant_pending.pop(completed_tenant, None)
                self._slots.release()

        future.add_done_callback(finished)
        return future

    def cancel(self, execution_id: str) -> bool:
        """Cancel queued work or signal the supervisor to stop a running process."""
        with self._lock:
            future = self._futures.get(execution_id)
        if future is None:
            return False
        if future.cancel():
            return True
        # The Future may have completed and its ID may have been submitted
        # again between the first lookup and this cancellation request.
        # Verify object identity while holding the lock so a stale cancel
        # cannot be redirected to a newer Future using the same execution ID.
        with self._lock:
            if self._futures.get(execution_id) is not future:
                return False
            cancel = getattr(self.supervisor, "cancel_internal", None)
            if cancel is None:
                cancel = getattr(self.supervisor, "cancel", None)
            if cancel is None:
                return False
            return bool(cancel(execution_id))

    def shutdown(self, *, wait: bool = True, cancel_pending: bool = False) -> None:
        """Stop accepting tasks and optionally cancel tasks not yet started."""
        with self._lock:
            self._closed = True
        self._executor.shutdown(wait=wait, cancel_futures=cancel_pending)

    def snapshot(self) -> dict[str, object]:
        """Return a point-in-time view of bounded dispatch and task states."""
        with self._lock:
            futures = tuple(self._futures.values())
            tenant_pending = dict(self._tenant_pending)
            closed = self._closed
        # Future state is sampled without holding the submission lock; counts
        # are intentionally documented as an approximate point-in-time view.
        queued = sum(1 for future in futures if not future.running() and not future.done())
        running = sum(1 for future in futures if future.running())
        return {
            "max_workers": self.max_workers,
            "max_pending": self.max_pending,
            "max_pending_per_tenant": self.max_pending_per_tenant,
            "tenant_pending": tenant_pending,
            "pending": len(futures),
            "queued": queued,
            "running": running,
            "closed": closed,
            "bounded": True,
            "counts_consistent": False,
            "cancellation_scope": "queued_or_active_external_process",
        }
