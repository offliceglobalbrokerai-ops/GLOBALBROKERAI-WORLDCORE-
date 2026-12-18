"""Durable worker supervisor with idempotency and conservative crash recovery."""
from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from typing import Any

from worldcore.kernel.execution import ExecutionRequest, KernelExecutionGateway
from worldcore.plugins.sandbox import SandboxExecutionCancelled


class ExecutionAlreadyInProgress(RuntimeError):
    """Raised when an execution ID is already queued or running."""


class ExecutionSupervisor:
    """Persist execution state and delegate work to the fail-closed gateway.

    This supervisor is synchronous by design: concurrency is delegated to the
    deployment's process manager. Optional startup recovery marks only records
    older than an explicit staleness cutoff interrupted; work is never replayed
    automatically.
    """

    def __init__(
        self, kernel: Any, gateway: KernelExecutionGateway, *,
        recover_on_startup: bool = False, recovery_before: str | None = None,
    ) -> None:
        if recover_on_startup and (
            not isinstance(recovery_before, str) or not recovery_before.strip()
        ):
            raise ValueError(
                "recovery_before is required when recovering stale executions"
            )
        if not recover_on_startup and recovery_before is not None:
            raise ValueError("recovery_before requires recover_on_startup=True")
        self.kernel = kernel
        self.gateway = gateway
        self.store = kernel.store
        self.recovered_on_startup = (
            self.store.recover_interrupted_executions(
                self._now(), older_than=recovery_before
            ) if recover_on_startup else 0
        )

    @staticmethod
    def _now() -> str:
        return datetime.now(UTC).isoformat()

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
        return self.store.get_execution(execution_id)

    def cancel(self, execution_id: str) -> bool:
        """Cancel an active external process; queued futures are handled by the pool."""
        return self.gateway.cancel(execution_id)

    def run(self, execution_id: str, request: ExecutionRequest) -> dict[str, object]:
        if not isinstance(execution_id, str) or not execution_id.strip() or len(execution_id) > 128:
            raise ValueError("execution_id must be a non-empty string of at most 128 characters")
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
            return existing

        if not self.store.transition_execution(
            execution_id, "queued", "running", self._now()
        ):
            raise RuntimeError("could not claim queued execution")
        try:
            self.kernel.record_event(
                "kernel.execution.started",
                {"execution_id": execution_id, "tenant_id": request.tenant_id,
                 "module_id": request.module_id},
                actor_id="kernel-worker",
                event_id=f"execution:{execution_id}:started",
            )
            result = self.gateway.execute(request, execution_id=execution_id)
            safe_result = {
                "plugin_id": result.plugin_id,
                "return_code": result.return_code,
                "output": result.output,
            }
            if not self.store.transition_execution(
                execution_id, "running", "succeeded", self._now(), result=safe_result
            ):
                raise RuntimeError("execution state changed before success was recorded")
            self.kernel.record_event(
                "kernel.execution.succeeded",
                {"execution_id": execution_id, "tenant_id": request.tenant_id,
                 "module_id": request.module_id},
                actor_id="kernel-worker",
                event_id=f"execution:{execution_id}:succeeded",
            )
        except Exception as exc:
            current = self.get(execution_id)
            terminal_status = "cancelled" if isinstance(exc, SandboxExecutionCancelled) else "failed"
            transitioned_to_failed = bool(
                current is not None
                and current["status"] == "running"
                and self.store.transition_execution(
                    execution_id, "running", terminal_status, self._now(),
                    error_code=type(exc).__name__,
                )
            )
            if transitioned_to_failed:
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
            # Never rewrite a terminal success as failed if its trailing audit write fails.
            raise
        record = self.get(execution_id)
        if record is None:
            raise RuntimeError("completed execution record could not be loaded")
        return record
