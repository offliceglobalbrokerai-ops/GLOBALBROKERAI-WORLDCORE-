"""Explicitly invoked AI task worker; no background thread starts implicitly."""

from __future__ import annotations

from typing import Any

from worldcore.ai.orchestrator import AIOrchestrator, GenerationRequest
from worldcore.database import TaskStore


class TaskWorker:
    """Claims durable tasks and finalizes only with the current lease token."""

    def __init__(
        self, store: TaskStore, orchestrator: AIOrchestrator, *,
        lease_seconds: float = 120.0,
    ) -> None:
        self.store = store
        self.orchestrator = orchestrator
        self.lease_seconds = lease_seconds

    def run_task(
        self, task_id: str, *, tenant_id: str | None = None
    ) -> dict[str, Any] | None:
        task = self.store.claim_task(
            task_id, tenant_id=tenant_id, lease_seconds=self.lease_seconds
        )
        if task is None:
            return None
        return self._execute(task)

    def run_once(self, *, tenant_id: str | None = None) -> dict[str, Any] | None:
        task = self.store.claim_task(
            tenant_id=tenant_id, lease_seconds=self.lease_seconds
        )
        if task is None:
            return None
        return self._execute(task)

    def _execute(self, task: dict[str, Any]) -> dict[str, Any]:
        task_id = str(task["task_id"])
        lease_token = str(task["lease_token"])
        tenant_id = task.get("tenant_id")
        try:
            result = self.orchestrator.generate(
                GenerationRequest(
                    prompt=str(task["prompt"]),
                    provider=str(task["provider"]),
                    model=str(task["model"]),
                )
            )
        except Exception as exc:
            failed = self.store.set_task_state(
                task_id, "failed", error=type(exc).__name__,
                tenant_id=tenant_id, lease_token=lease_token,
            )
            if failed is None:
                raise RuntimeError(
                    "claimed task lease expired or was replaced before failure could be recorded"
                ) from exc
            return failed
        completed = self.store.set_task_state(
            task_id, "succeeded", result=result.text,
            tenant_id=tenant_id, lease_token=lease_token,
        )
        if completed is None:
            raise RuntimeError(
                "claimed task lease expired or was replaced before completion"
            )
        return completed
