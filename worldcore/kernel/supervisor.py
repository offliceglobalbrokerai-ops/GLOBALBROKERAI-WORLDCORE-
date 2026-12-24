"""Durable worker supervisor with idempotency, leases and conservative recovery."""
from __future__ import annotations

import hashlib
import json
import math
import secrets
from datetime import UTC, datetime, timedelta
from threading import Event, RLock, Thread
from typing import Any

from worldcore.kernel.events import Event
from worldcore.kernel.execution import ExecutionRequest, KernelExecutionGateway
from worldcore.plugins.sandbox import SandboxExecutionCancelled


class ExecutionAlreadyInProgress(RuntimeError):
    """Raised when an execution ID is already queued or running."""


class ExecutionLeaseLost(RuntimeError):
    """Raised when a worker can no longer prove ownership of its execution."""


class ExecutionSupervisor:
    """Persist execution state and run work under a renewable SQLite lease.

    The heartbeat thread renews the lease while the synchronous gateway is
    executing. If ownership cannot be renewed, the external process is asked
    to stop and the worker is forbidden from committing a terminal result.
    """

    def __init__(
        self, kernel: Any, gateway: KernelExecutionGateway, *,
        recover_on_startup: bool = False, recovery_before: str | None = None,
        lease_seconds: float = 60.0, heartbeat_interval_seconds: float = 15.0,
    ) -> None:
        if recover_on_startup and (
            not isinstance(recovery_before, str) or not recovery_before.strip()
        ):
            raise ValueError(
                "recovery_before is required when recovering stale executions"
            )
        if not recover_on_startup and recovery_before is not None:
            raise ValueError("recovery_before requires recover_on_startup=True")
        for name, value in (
            ("lease_seconds", lease_seconds),
            ("heartbeat_interval_seconds", heartbeat_interval_seconds),
        ):
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
                raise ValueError(f"{name} must be a finite positive number")
        if heartbeat_interval_seconds >= lease_seconds:
            raise ValueError("heartbeat_interval_seconds must be shorter than lease_seconds")
        self.kernel = kernel
        self.gateway = gateway
        self.store = kernel.store
        self.lease_seconds = float(lease_seconds)
        self.heartbeat_interval_seconds = float(heartbeat_interval_seconds)
        self._active_lock = RLock()
        self._metrics_lock = RLock()
        self._lease_renewal_failures = 0
        self._lease_losses = 0
        self._cancellation_requests = 0
        self._cancellations_confirmed = 0
        self._active_executions: dict[str, tuple[str, str, str]] = {}
        self._starting_executions: set[str] = set()
        self._cancel_intents: set[str] = set()
        # Complete recovery before subscribing callbacks so a failed startup
        # lock cannot leak partially initialized subscriptions.
        self.orphan_recovery: dict[str, int] | None = None
        if recover_on_startup:
            with self.store.exclusive_recovery_lock():
                recovery_time = self._now()
                stale_executions = self.store.list_recoverable_executions(
                    recovery_time, older_than=recovery_before
                )
                self.recovered_on_startup = self.store.recover_interrupted_executions(
                    recovery_time, older_than=recovery_before
                )
                # Only terminate OS containment groups after the durable CAS has
                # moved that exact execution out of "running". A late heartbeat
                # therefore wins safely and its process is never killed here.
                interrupted_ids = [
                    str(row["execution_id"])
                    for row in stale_executions
                    if (
                        (record := self.store.get_execution(str(row["execution_id"])))
                        is not None
                        and record["status"] == "interrupted"
                    )
                ]
                recover_orphans = getattr(
                    self.gateway, "recover_orphaned_executions", None
                )
                if interrupted_ids and callable(recover_orphans):
                    self.orphan_recovery = recover_orphans(interrupted_ids)
        else:
            self.recovered_on_startup = 0
        self._unsubscribe_events = [
            kernel.events.subscribe("kernel.capability.revoked", self._on_capability_revoked),
            kernel.events.subscribe("kernel.tenant_capability.revoked", self._on_tenant_capability_revoked),
            kernel.events.subscribe("kernel.module.disabled", self._on_module_disabled),
            kernel.events.subscribe("kernel.module.unregistered", self._on_module_disabled),
        ]

    @staticmethod
    def _now() -> str:
        return datetime.now(UTC).isoformat()

    def _lease_expiry(self) -> str:
        return (datetime.now(UTC) + timedelta(seconds=self.lease_seconds)).isoformat()

    @staticmethod
    def _request_hash(request: ExecutionRequest) -> str:
        body = {
            "tenant_id": request.tenant_id,
            "module_id": request.module_id,
            "plugin_id": request.plugin_id,
            "version": request.version,
            "permission": request.permission,
            "package_root": request.package_root,
            "entrypoint": request.entrypoint,
            "payload": request.payload,
            "cpu_units": request.cpu_units,
            "memory_mb": request.memory_mb,
            "principal_id": request.principal_id,
        }
        encoded = json.dumps(body, sort_keys=True, separators=(",", ":"), allow_nan=False)
        return hashlib.sha256(encoded.encode("utf-8")).hexdigest()

    def get(self, execution_id: str) -> dict[str, object] | None:
        return self.store.get_execution(execution_id)

    def prepare(
        self, execution_id: str, request: ExecutionRequest
    ) -> dict[str, object]:
        """Persist an idempotent queued execution before dispatch to the worker pool."""
        if (
            not isinstance(execution_id, str)
            or not execution_id.strip()
            or len(execution_id) > 128
        ):
            raise ValueError("execution_id must be a non-empty string of at most 128 characters")
        request_hash = self._request_hash(request)
        created_at = self._now()
        created_event = Event(
            "kernel.execution.queued",
            {"execution_id": execution_id, "tenant_id": request.tenant_id,
             "module_id": request.module_id},
            event_id=f"execution:{execution_id}:queued",
        )
        created = self.store.create_execution(
            execution_id, request.tenant_id, request.module_id, request_hash, created_at,
            event_id=created_event.event_id, event_name=created_event.name,
            event_payload=created_event.payload, actor_id="kernel-worker",
        )
        if created:
            self.kernel.events.publish(created_event)
        record = self.get(execution_id)
        if record is None:
            raise RuntimeError("prepared execution record could not be loaded")
        if not created and record["request_hash"] != request_hash:
            raise ValueError("execution ID already exists with different request content")
        return record

    def cancel_queued(self, execution_id: str) -> bool:
        """Persist queued cancellation and its audit event in one transaction."""
        updated_at = self._now()
        event = Event(
            "kernel.execution.cancelled",
            {"execution_id": execution_id, "reason": "cancelled_before_start"},
            event_id=f"execution:{execution_id}:cancelled",
        )
        transitioned = self.store.transition_execution(
            execution_id, "queued", "cancelled", updated_at,
            error_code="cancelled_before_start",
            event_id=event.event_id, event_name=event.name,
            event_payload=event.payload, actor_id="kernel-worker-pool",
        )
        if transitioned:
            self.kernel.events.publish(event)
        return transitioned

    def _cancel_matching(
        self, module_id: object, capability: object = None, tenant_id: object = None
    ) -> None:
        if not isinstance(module_id, str):
            return
        with self._active_lock:
            execution_ids = [
                execution_id
                for execution_id, (active_tenant, active_module, active_capability)
                in self._active_executions.items()
                if active_module == module_id
                and (capability is None or active_capability == capability)
                and (tenant_id is None or active_tenant == tenant_id)
            ]
        for execution_id in execution_ids:
            try:
                self.gateway.cancel(execution_id)
            except Exception:
                # Revocation remains committed; process termination is best effort.
                pass

    def _on_capability_revoked(self, event: Any) -> None:
        self._cancel_matching(
            event.payload.get("module_id"), event.payload.get("capability")
        )

    def _on_tenant_capability_revoked(self, event: Any) -> None:
        self._cancel_matching(
            event.payload.get("module_id"), event.payload.get("capability"),
            event.payload.get("tenant_id"),
        )

    def _on_module_disabled(self, event: Any) -> None:
        self._cancel_matching(event.payload.get("module_id"))

    def metrics(self) -> dict[str, object]:
        """Return bounded aggregate execution and lease metrics without tenant labels."""
        with self._metrics_lock:
            lease_renewal_failures = self._lease_renewal_failures
            lease_losses = self._lease_losses
            cancellation_requests = self._cancellation_requests
            cancellations_confirmed = self._cancellations_confirmed
        with self._active_lock:
            active_workers = len(self._active_executions)
        return {
            "execution_counts": self.store.execution_status_counts(),
            "timing": self.store.execution_timing_metrics(),
            "active_workers": active_workers,
            "recovered_on_startup": self.recovered_on_startup,
            "orphan_process_recovery": self.orphan_recovery,
            "lease_renewal_failures": lease_renewal_failures,
            "lease_losses": lease_losses,
            "cancellation_requests": cancellation_requests,
            "cancellations_confirmed": cancellations_confirmed,
        }

    def close(self) -> None:
        """Unsubscribe lifecycle hooks when this supervisor is permanently retired."""
        for unsubscribe in self._unsubscribe_events:
            unsubscribe()
        self._unsubscribe_events.clear()

    def cancel(self, execution_id: str) -> bool:
        """Cancel queued work durably or signal a currently owned process."""
        if not isinstance(execution_id, str) or not execution_id.strip():
            return False
        with self._active_lock:
            active = execution_id in self._active_executions
            starting = execution_id in self._starting_executions
            if starting and not active:
                self._cancel_intents.add(execution_id)
        with self._metrics_lock:
            self._cancellation_requests += 1
        if starting and not active:
            confirmed = True
        elif active:
            confirmed = bool(self.gateway.cancel(execution_id))
        else:
            record = self.store.get_execution(execution_id)
            if record is None or record["status"] != "queued":
                confirmed = False
            else:
                # The compare-and-set closes the race with a worker claiming the row.
                confirmed = self.cancel_queued(execution_id)
        if confirmed:
            with self._metrics_lock:
                self._cancellations_confirmed += 1
        return confirmed

    def _start_heartbeat(self, execution_id: str, owner_token: str) -> tuple[Event, Event, Thread]:
        stop = Event()
        lease_lost = Event()

        def renew() -> None:
            while not stop.wait(self.heartbeat_interval_seconds):
                try:
                    now = self._now()
                    renewed = self.store.heartbeat_execution(
                        execution_id, owner_token, now, self._lease_expiry()
                    )
                except Exception:
                    renewed = False
                if not renewed:
                    with self._metrics_lock:
                        self._lease_renewal_failures += 1
                        self._lease_losses += 1
                    lease_lost.set()
                    try:
                        self.gateway.cancel(execution_id)
                    except Exception:
                        # Ownership is already lost; cancellation remains best effort.
                        pass
                    return

        thread = Thread(
            target=renew, name=f"kernel-lease-{execution_id}", daemon=True
        )
        thread.start()
        return stop, lease_lost, thread

    def run(self, execution_id: str, request: ExecutionRequest) -> dict[str, object]:
        if not isinstance(execution_id, str) or not execution_id.strip() or len(execution_id) > 128:
            raise ValueError("execution_id must be a non-empty string of at most 128 characters")
        with self._active_lock:
            if execution_id in self._active_executions or execution_id in self._starting_executions:
                raise ExecutionAlreadyInProgress(execution_id)
            self._starting_executions.add(execution_id)
        try:
            request_hash = self._request_hash(request)
            created_at = self._now()
            created_event = Event(
                "kernel.execution.queued",
                {"execution_id": execution_id, "tenant_id": request.tenant_id,
                 "module_id": request.module_id},
                event_id=f"execution:{execution_id}:queued",
            )
            created = self.store.create_execution(
                execution_id, request.tenant_id, request.module_id, request_hash, created_at,
                event_id=created_event.event_id, event_name=created_event.name,
                event_payload=created_event.payload, actor_id="kernel-worker",
            )
            if created:
                self.kernel.events.publish(created_event)
            if not created:
                existing = self.get(execution_id)
                if existing is None:
                    raise RuntimeError("execution record disappeared")
                if existing["request_hash"] != request_hash:
                    raise ValueError("execution ID already exists with different request content")
                if existing["status"] == "running":
                    raise ExecutionAlreadyInProgress(execution_id)
                if existing["status"] != "queued":
                    with self._active_lock:
                        self._starting_executions.discard(execution_id)
                        self._cancel_intents.discard(execution_id)
                    return existing

            with self._active_lock:
                cancellation_requested = execution_id in self._cancel_intents
                self._starting_executions.discard(execution_id)
                self._cancel_intents.discard(execution_id)
                if not cancellation_requested:
                    self._active_executions[execution_id] = (
                        request.tenant_id, request.module_id, request.permission
                    )
            if cancellation_requested:
                self.cancel_queued(execution_id)
                cancelled_record = self.get(execution_id)
                if cancelled_record is None:
                    raise RuntimeError("cancelled execution record could not be loaded")
                return cancelled_record
        except BaseException:
            with self._active_lock:
                self._starting_executions.discard(execution_id)
                self._cancel_intents.discard(execution_id)
            raise

        owner_token = secrets.token_urlsafe(32)
        claimed_at = self._now()
        with self._active_lock:
            # The execution is already tracked as active before the claim;
            # holding this lock through CAS closes the revoke/cancel race.
            try:
                started_event = Event(
                    "kernel.execution.started",
                    {"execution_id": execution_id, "tenant_id": request.tenant_id,
                     "module_id": request.module_id},
                    event_id=f"execution:{execution_id}:started",
                )
                claimed = self.store.claim_execution(
                    execution_id, owner_token, claimed_at, self._lease_expiry(),
                    event_id=started_event.event_id, event_name=started_event.name,
                    event_payload=started_event.payload, actor_id="kernel-worker",
                )
            except BaseException:
                self._active_executions.pop(execution_id, None)
                clear_cancelled = getattr(self.gateway, "clear_cancelled", None)
                if callable(clear_cancelled):
                    clear_cancelled(execution_id)
                raise
            if not claimed:
                self._active_executions.pop(execution_id, None)
                clear_cancelled = getattr(self.gateway, "clear_cancelled", None)
                if callable(clear_cancelled):
                    clear_cancelled(execution_id)
                current = self.get(execution_id)
                if current is not None and current["status"] in {
                    "cancelled", "succeeded", "failed", "interrupted"
                }:
                    return current
                raise RuntimeError("could not atomically claim queued execution")

        stop_heartbeat, lease_lost, heartbeat_thread = self._start_heartbeat(
            execution_id, owner_token
        )
        terminal_commit_attempted = False
        try:
            self.kernel.events.publish(started_event)
            result = self.gateway.execute(request, execution_id=execution_id)
            if lease_lost.is_set():
                raise ExecutionLeaseLost("worker lease was lost while execution was running")
            safe_result = {
                "plugin_id": result.plugin_id,
                "return_code": result.return_code,
                "output": result.output,
            }
            succeeded_at = self._now()
            success_event = Event(
                "kernel.execution.succeeded",
                {"execution_id": execution_id, "tenant_id": request.tenant_id,
                 "module_id": request.module_id},
                event_id=f"execution:{execution_id}:succeeded",
            )
            terminal_commit_attempted = True
            if not self.store.transition_execution_owned(
                execution_id, owner_token, "running", "succeeded", succeeded_at,
                result=safe_result, event_id=success_event.event_id,
                event_name=success_event.name, event_payload=success_event.payload,
                actor_id="kernel-worker",
            ):
                raise ExecutionLeaseLost("worker could not commit success after lease validation")
            self.kernel.events.publish(success_event)
        except Exception as exc:
            terminal_status = "cancelled" if isinstance(exc, SandboxExecutionCancelled) else "failed"
            if isinstance(exc, ExecutionLeaseLost):
                terminal_status = "interrupted"
            transitioned = False
            if not lease_lost.is_set() and not terminal_commit_attempted:
                try:
                    failed_at = self._now()
                    failure_event = Event(
                        f"kernel.execution.{terminal_status}",
                        {"execution_id": execution_id, "tenant_id": request.tenant_id,
                         "module_id": request.module_id, "error_code": type(exc).__name__},
                        event_id=f"execution:{execution_id}:{terminal_status}",
                    )
                    transitioned = self.store.transition_execution_owned(
                        execution_id, owner_token, "running", terminal_status, failed_at,
                        error_code=type(exc).__name__,
                        event_id=failure_event.event_id, event_name=failure_event.name,
                        event_payload=failure_event.payload, actor_id="kernel-worker",
                    )
                    if transitioned:
                        self.kernel.events.publish(failure_event)
                except Exception:
                    # State and audit share one transaction; storage failure leaves
                    # the running lease for conservative recovery.
                    transitioned = False
            raise
        finally:
            with self._active_lock:
                self._active_executions.pop(execution_id, None)
            clear_cancelled = getattr(self.gateway, "clear_cancelled", None)
            if callable(clear_cancelled):
                clear_cancelled(execution_id)
            stop_heartbeat.set()
            heartbeat_thread.join(timeout=max(1.0, self.heartbeat_interval_seconds + 1.0))

        record = self.get(execution_id)
        if record is None:
            raise RuntimeError("completed execution record could not be loaded")
        return record
