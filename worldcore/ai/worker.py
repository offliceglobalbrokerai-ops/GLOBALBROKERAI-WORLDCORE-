"""Explicitly invoked AI task worker; no background thread starts implicitly."""

from __future__ import annotations

from typing import Any

from worldcore.ai.orchestrator import AIOrchestrator, GenerationRequest
from worldcore.database import TaskStore


class TaskWorker:
    """Claims queued tasks atomically and records terminal outcomes."""

    def __init__(self, store: TaskStore, orchestrator: AIOrchestrator) -> None:
        self.store = store
        self.orchestrator = orchestrator

    def run_task(
        self, task_id: str, *, tenant_id: str | None = None
    ) -> dict[str, Any] | None:
        task = self.store.claim_task(task_id, tenant_id=tenant_id)
        if task is None:
            return None
        return self._execute(task)

    def run_once(self) -> dict[str, Any] | None:
        # Unscoped workers process only local Free Core tasks.
        task = self.store.claim_task(tenant_id=None)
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
                )
            )
        except Exception as exc:
            failed = self.store.set_task_state(
                task_id, "failed", error=type(exc).__name__,
                tenant_id=task.get("tenant_id"),
            )
            if failed is None:
                raise RuntimeError("claimed task could not be marked failed") from exc
            return failed
        completed = self.store.set_task_state(
            task_id, "succeeded", result=result.text,
            tenant_id=task.get("tenant_id"),
        )
        if completed is None:
            raise RuntimeError("claimed task could not be marked succeeded")
        return completed
