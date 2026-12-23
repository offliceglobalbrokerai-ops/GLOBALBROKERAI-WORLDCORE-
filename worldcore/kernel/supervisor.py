"""Durable worker supervisor with idempotency, leases and conservative recovery."""
from __future__ import annotations

import hashlib
import json
import math
import secrets
from datetime import UTC, datetime, timedelta
from threading import Event, Thread
from typing import Any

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
        tenant_access: Any | None = None,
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
            if (
                isinstance(value, bool) or not isinstance(value, (int, float))
                or not math.isfinite(value) or value <= 0
            ):
                raise ValueError(f"{name} must be a finite positive number")
        if heartbeat_interval_seconds >= lease_seconds:
            raise ValueError("heartbeat_interval_seconds must be shorter than lease_seconds")
        self.kernel = kernel
        self.gateway = gateway
        self.tenant_access = tenant_access
        self.store = kernel.store
        self.lease_seconds = float(lease_seconds)
        self.heartbeat_interval_seconds = float(heartbeat_interval_seconds)
        self.recovered_on_startup = (
            self.store.recover_interrupted_executions(
                self._now(), older_than=recovery_before
            ) if recover_on_startup else 0
        )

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
        }
        encoded = json.dumps(body, sort_keys=True, separators=(",", ":"), allow_nan=False)
        return hashlib.sha256(encoded.encode("utf-8")).hexdigest()

    def get(self, execution_id: str) -> dict[str, object] | None:
        """Internal lookup; API handlers must use get_for_tenant instead."""
        return self.store.get_execution(execution_id)

    def get_for_tenant(
        self, execution_id: str, *, tenant_id: str, actor_id: str,
    ) -> dict[str, object] | None:
        """Return execution metadata only after membership and ownership checks."""
        if self.tenant_access is None:
            raise PermissionError("tenant access service is required for tenant execution reads")
        record = self.store.get_execution(execution_id)
        if record is None or record.get("tenant_id") != tenant_id:
            return None
        self.tenant_access.resolve(tenant_id, actor_id, "viewer")
        return record

    def cancel(self, execution_id: str, *, tenant_id: str, actor_id: str) -> bool:
        """Authorize membership and tenant ownership before cancelling an execution."""
        if self.tenant_access is None:
            raise PermissionError("tenant access service is required for public cancellation")
        if (
            not isinstance(execution_id, str) or not execution_id.strip()
            or len(execution_id) > 128
        ):
            raise ValueError("execution_id must be a non-empty string of at most 128 characters")
        record = self.store.get_execution(execution_id)
        if record is None or record.get("tenant_id") != tenant_id:
            return False
        self.tenant_access.resolve(tenant_id, actor_id, "member")
        return self.gateway.cancel(execution_id)

    def cancel_internal(self, execution_id: str) -> bool:
        """Trusted in-process worker control; never expose this as an API endpoint."""
        return self.gateway.cancel(execution_id)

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

    def run_for_actor(
        self, execution_id: str, request: ExecutionRequest, *, actor_id: str,
    ) -> dict[str, object]:
        """Authorize an authenticated actor before creating or executing tenant work.

        The caller must derive actor_id from a validated account session, never
        from request JSON. Tenant membership is re-resolved for every submission.
        """
        if self.tenant_access is None:
            raise PermissionError("tenant access service is required for public execution")
        if (
            not isinstance(actor_id, str) or not actor_id.strip()
            or actor_id != actor_id.strip() or len(actor_id) > 128
        ):
            raise PermissionError("an authenticated actor is required for execution")
        if not isinstance(request, ExecutionRequest):
            raise TypeError("request must be an ExecutionRequest")
        if (
            not isinstance(request.tenant_id, str) or not request.tenant_id.strip()
            or request.tenant_id != request.tenant_id.strip()
            or len(request.tenant_id) > 128
        ):
            raise ValueError("request tenant_id must be a non-empty tenant identifier")
        # This is the authorization boundary: resolve membership before any
        # durable execution record, lease, audit event, quota reservation or process.
        self.tenant_access.resolve(request.tenant_id, actor_id, "member")
        return self.run(execution_id, request, actor_id=actor_id)

    def run(
        self, execution_id: str, request: ExecutionRequest, *,
        actor_id: str = "kernel-worker",
    ) -> dict[str, object]:
        """Run an already-authorized task and attribute its audit events to its actor."""
        if not isinstance(execution_id, str) or not execution_id.strip() or len(execution_id) > 128:
            raise ValueError("execution_id must be a non-empty string of at most 128 characters")
        if not isinstance(actor_id, str) or not actor_id.strip() or actor_id != actor_id.strip():
            raise ValueError("actor_id must be a non-empty identifier")
        request_hash = self._request_hash(request)
        created = self.store.create_execution(
            execution_id, request.tenant_id, request.module_id, request_hash, self._now()
        )
        if not created:
            existing = self.get(execution_id)
            if existing is None:
                raise RuntimeError("execution record disappeared")
            if existing["status"] in {"queued", "running"}:
                raise ExecutionAlreadyInProgress(execution_id)
            if existing["request_hash"] != request_hash:
                raise ValueError("execution ID already exists with different request content")
            return existing

        owner_token = secrets.token_urlsafe(32)
        claimed_at = self._now()
        if not self.store.claim_execution(
            execution_id, owner_token, claimed_at, self._lease_expiry()
        ):
            raise RuntimeError("could not atomically claim queued execution")

        stop_heartbeat, lease_lost, heartbeat_thread = self._start_heartbeat(
            execution_id, owner_token
        )
        try:
            self.kernel.record_event(
                "kernel.execution.started",
                {"execution_id": execution_id, "tenant_id": request.tenant_id,
                 "module_id": request.module_id},
                actor_id=actor_id,
                event_id=f"execution:{execution_id}:started",
            )
            result = self.gateway.execute(request, execution_id=execution_id)
            if lease_lost.is_set():
                raise ExecutionLeaseLost("worker lease was lost while execution was running")
            safe_result = {
                "plugin_id": result.plugin_id,
                "return_code": result.return_code,
                "output": result.output,
            }
            if not self.store.transition_execution_owned(
                execution_id, owner_token, "running", "succeeded", self._now(),
                result=safe_result,
            ):
                raise ExecutionLeaseLost("worker could not commit success after lease validation")
            self.kernel.record_event(
                "kernel.execution.succeeded",
                {"execution_id": execution_id, "tenant_id": request.tenant_id,
                 "module_id": request.module_id},
                actor_id=actor_id,
                event_id=f"execution:{execution_id}:succeeded",
            )
        except Exception as exc:
            terminal_status = (
                "cancelled" if isinstance(exc, SandboxExecutionCancelled) else "failed"
            )
            if isinstance(exc, ExecutionLeaseLost):
                terminal_status = "interrupted"
            transitioned = False
            if not lease_lost.is_set():
                try:
                    transitioned = self.store.transition_execution_owned(
                        execution_id, owner_token, "running", terminal_status, self._now(),
                        error_code=type(exc).__name__,
                    )
                except Exception:
                    transitioned = False
            if transitioned:
                try:
                    self.kernel.record_event(
                        f"kernel.execution.{terminal_status}",
                        {"execution_id": execution_id, "tenant_id": request.tenant_id,
                         "module_id": request.module_id, "error_code": type(exc).__name__},
                        actor_id="kernel-worker",
                        event_id=f"execution:{execution_id}:{terminal_status}",
                    )
                except Exception:
                    # Durable execution state remains authoritative if audit storage is unavailable.
                    pass
            raise
        finally:
            stop_heartbeat.set()
            heartbeat_thread.join(timeout=max(1.0, self.heartbeat_interval_seconds + 1.0))

        record = self.get(execution_id)
        if record is None:
            raise RuntimeError("completed execution record could not be loaded")
        return record
