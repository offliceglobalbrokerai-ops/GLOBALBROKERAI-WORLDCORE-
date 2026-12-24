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
            raise ValueError("max_pending_per_tenant must be a positive integer no greater than max_pending")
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
        self._rejected_capacity = 0
        self._rejected_tenant = 0
        self._cancellation_requests = 0
        self._cancellations_confirmed = 0
        self._cancellation_failures = 0

    def submit(self, execution_id: str, request: ExecutionRequest) -> Future:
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
                raise ValueError("request tenant_id must be a non-empty string of at most 128 characters")
            tenant_pending = self._tenant_pending.get(tenant_id, 0)
            if tenant_pending >= self.max_pending_per_tenant:
                self._rejected_tenant += 1
                raise WorkerPoolFull("tenant worker-pool capacity reached")
            if not self._slots.acquire(blocking=False):
                self._rejected_capacity += 1
                raise WorkerPoolFull("worker pool capacity reached")
            try:
                future = self._executor.submit(self.supervisor.run, execution_id, request)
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
        with self._lock:
            self._cancellation_requests += 1
        if future.cancel():
            cancel_queued = getattr(self.supervisor, "cancel_queued", None)
            if callable(cancel_queued) and not cancel_queued(execution_id):
                with self._lock:
                    self._cancellation_failures += 1
                raise RuntimeError("queued future was cancelled but durable execution state did not transition")
            with self._lock:
                self._cancellations_confirmed += 1
            return True
        # The Future may have completed and its ID may have been submitted
        # again between the first lookup and this cancellation request.
        # Verify object identity while holding the lock so a stale cancel
        # cannot be redirected to a newer Future using the same execution ID.
        with self._lock:
            if self._futures.get(execution_id) is not future:
                return False
            cancel = getattr(self.supervisor, "cancel", None)
        if not callable(cancel):
            with self._lock:
                self._cancellation_failures += 1
            return False
        # Never call supervisor code while holding the pool lock: cancellation
        # may synchronously trigger worker completion callbacks that need it.
        try:
            confirmed = bool(cancel(execution_id))
        except Exception:
            with self._lock:
                self._cancellation_failures += 1
            raise
        with self._lock:
            if confirmed:
                self._cancellations_confirmed += 1
            else:
                self._cancellation_failures += 1
        return confirmed

    def shutdown(self, *, wait: bool = True, cancel_pending: bool = False) -> None:
        """Stop accepting tasks and persist cancellation of queued executions."""
        with self._lock:
            self._closed = True
            pending = tuple(self._futures.items()) if cancel_pending else ()

        first_error: BaseException | None = None
        for execution_id, future in pending:
            # Future.cancel() is the atomic queued-vs-running decision. Only
            # when it succeeds may the durable supervisor mark the execution
            # cancelled; running work remains under normal shutdown handling.
            if not future.cancel():
                continue
            cancel_queued = getattr(self.supervisor, "cancel_queued", None)
            if callable(cancel_queued):
                try:
                    if not cancel_queued(execution_id):
                        raise RuntimeError(
                            "queued future was cancelled but durable execution state did not transition"
                        )
                except BaseException as exc:
                    if first_error is None:
                        first_error = exc

        # All queued futures were explicitly considered above. Avoid a second
        # executor-level cancellation path that would bypass durable state.
        self._executor.shutdown(wait=wait, cancel_futures=False)
        if first_error is not None:
            raise first_error

    def snapshot(self) -> dict[str, object]:
        """Return a point-in-time view of bounded dispatch and task states."""
        with self._lock:
            futures = tuple(self._futures.values())
            tenant_pending = dict(self._tenant_pending)
            closed = self._closed
            rejected_capacity = self._rejected_capacity
            rejected_tenant = self._rejected_tenant
            cancellation_requests = self._cancellation_requests
            cancellations_confirmed = self._cancellations_confirmed
            cancellation_failures = self._cancellation_failures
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
            "rejected_capacity": rejected_capacity,
            "rejected_tenant": rejected_tenant,
            "cancellation_requests": cancellation_requests,
            "cancellations_confirmed": cancellations_confirmed,
            "cancellation_failures": cancellation_failures,
        }
