"""Explicitly invoked AI task worker; no background thread starts implicitly."""

from __future__ import annotations

import math
from threading import Event, Thread
from typing import Any

from worldcore.ai.orchestrator import AIOrchestrator, GenerationRequest
from worldcore.ai.providers import ProviderUnavailable
from worldcore.database import TaskStore


def _is_finite_number(value: int | float) -> bool:
    try:
        return math.isfinite(float(value))
    except (OverflowError, ValueError):
        return False


class TaskWorker:
    """Claims queued tasks atomically and records terminal outcomes."""

    def __init__(
        self,
        store: TaskStore,
        orchestrator: AIOrchestrator,
        *,
        request_timeout: float = 60.0,
        lease_seconds: float = 120.0,
        max_attempts: int = 3,
        max_running_per_scope: int = 2,
        retry_base_seconds: float = 2.0,
        retry_max_seconds: float = 300.0,
    ) -> None:
        if (
            isinstance(request_timeout, bool)
            or not isinstance(request_timeout, (int, float))
            or not _is_finite_number(request_timeout)
            or request_timeout <= 0
        ):
            raise ValueError("request_timeout must be a finite positive number")
        if (
            isinstance(lease_seconds, bool)
            or not isinstance(lease_seconds, (int, float))
            or not _is_finite_number(lease_seconds)
            or lease_seconds <= request_timeout
            or lease_seconds > 2_592_000
        ):
            raise ValueError(
                "lease_seconds must exceed request_timeout and not exceed 30 days"
            )
        if (
            isinstance(max_attempts, bool)
            or not isinstance(max_attempts, int)
            or not 1 <= max_attempts <= 100
        ):
            raise ValueError("max_attempts must be an integer between 1 and 100")
        self.store = store
        self.orchestrator = orchestrator
        self.request_timeout = float(request_timeout)
        self.lease_seconds = float(lease_seconds)
        if (
            isinstance(max_running_per_scope, bool)
            or not isinstance(max_running_per_scope, int)
            or not 1 <= max_running_per_scope <= 64
        ):
            raise ValueError(
                "max_running_per_scope must be an integer between 1 and 64"
            )
        if (
            isinstance(retry_base_seconds, bool)
            or not isinstance(retry_base_seconds, (int, float))
            or not _is_finite_number(retry_base_seconds)
            or retry_base_seconds < 0
            or retry_base_seconds > 86_400
        ):
            raise ValueError("retry_base_seconds must be finite and between 0 and 86400")
        if (
            isinstance(retry_max_seconds, bool)
            or not isinstance(retry_max_seconds, (int, float))
            or not _is_finite_number(retry_max_seconds)
            or retry_max_seconds < retry_base_seconds
            or retry_max_seconds > 86_400
        ):
            raise ValueError("retry_max_seconds must be finite and at least retry_base_seconds")
        self.max_attempts = max_attempts
        self.max_running_per_scope = max_running_per_scope
        self.retry_base_seconds = float(retry_base_seconds)
        self.retry_max_seconds = float(retry_max_seconds)

    def run_task(
        self, task_id: str, *, owner_id: str | None = None,
        tenant_id: str | None = None,
    ) -> dict[str, Any] | None:
        task = self.store.claim_task(
            task_id,
            owner_id=owner_id,
            tenant_id=tenant_id,
            lease_seconds=self.lease_seconds,
            max_attempts=self.max_attempts,
            max_running_per_scope=self.max_running_per_scope,
        )
        if task is None:
            return None
        return self._execute(task)

    def run_once(self) -> dict[str, Any] | None:
        task = self.store.claim_task(
            lease_seconds=self.lease_seconds,
            max_attempts=self.max_attempts,
            max_running_per_scope=self.max_running_per_scope,
        )
        if task is None:
            return None
        return self._execute(task)

    def _execute(self, task: dict[str, Any]) -> dict[str, Any]:
        task_id = str(task["task_id"])
        lease_token = str(task.get("lease_token") or "")
        if self.store.is_cancel_requested(task_id, lease_token):
            cancelled = self.store.set_task_state(
                task_id, "failed", error="TaskCancelled", lease_token=lease_token
            )
            if cancelled is None:
                raise RuntimeError("cancelled task could not be finalized")
            return cancelled

        heartbeat_stop = Event()
        heartbeat_interval = max(0.25, min(30.0, self.lease_seconds / 3.0))

        def maintain_lease() -> None:
            while not heartbeat_stop.wait(heartbeat_interval):
                if self.store.heartbeat_task(
                    task_id, lease_token, lease_seconds=self.lease_seconds
                ) is None:
                    return

        heartbeat = Thread(
            target=maintain_lease,
            name="worldcore-task-lease-heartbeat",
            daemon=True,
        )
        heartbeat.start()
        try:
            result = self.orchestrator.generate(
                GenerationRequest(
                    prompt=str(task["prompt"]),
                    provider=str(task["provider"]),
                    model=str(task["model"]),
                    timeout=self.request_timeout,
                )
            )
        except Exception as exc:
            heartbeat_stop.set()
            heartbeat.join(timeout=heartbeat_interval + 0.1)
            error_code = type(exc).__name__
            retryable = isinstance(
                exc, (ProviderUnavailable, TimeoutError, ConnectionError, OSError)
            )
            if retryable:
                attempt = int(task.get("attempt_count") or 1)
                delay = min(
                    self.retry_max_seconds,
                    self.retry_base_seconds * (2 ** max(0, attempt - 1)),
                )
                retried = self.store.retry_task(
                    task_id,
                    lease_token=lease_token,
                    error_code=error_code,
                    delay_seconds=delay,
                    max_attempts=self.max_attempts,
                )
                if retried is None:
                    raise RuntimeError("claimed task could not be safely retried") from exc
                return retried
            failed = self.store.set_task_state(
                task_id,
                "failed",
                error=error_code,
                lease_token=lease_token,
            )
            if failed is None:
                raise RuntimeError("claimed task could not be marked failed") from exc
            return failed
        finally:
            heartbeat_stop.set()
            if heartbeat.is_alive():
                heartbeat.join(timeout=heartbeat_interval + 0.1)

        if self.store.is_cancel_requested(task_id, lease_token):
            completed = self.store.set_task_state(
                task_id, "failed", error="TaskCancelled", lease_token=lease_token
            )
        else:
            completed = self.store.set_task_state(
                task_id,
                "succeeded",
                result=result.text,
                lease_token=lease_token,
            )
        if completed is None:
            raise RuntimeError("claimed task could not be finalized")
        return completed
