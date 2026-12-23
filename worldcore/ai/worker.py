"""Explicitly invoked AI task worker; no background thread starts implicitly."""

from __future__ import annotations

import math
from typing import Any

from worldcore.ai.orchestrator import AIOrchestrator, GenerationRequest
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
        self.max_attempts = max_attempts
        self.max_running_per_scope = max_running_per_scope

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
            failed = self.store.set_task_state(
                task_id,
                "failed",
                error=type(exc).__name__,
                lease_token=task.get("lease_token"),
            )
            if failed is None:
                raise RuntimeError("claimed task could not be marked failed") from exc
            return failed
        completed = self.store.set_task_state(
            task_id,
            "succeeded",
            result=result.text,
            lease_token=task.get("lease_token"),
        )
        if completed is None:
            raise RuntimeError("claimed task could not be marked succeeded")
        return completed
