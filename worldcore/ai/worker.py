"""Explicitly invoked AI task worker; no background thread starts implicitly."""

from __future__ import annotations

from typing import Any
from uuid import uuid4

from worldcore.ai.orchestrator import AIOrchestrator, GenerationRequest
from worldcore.database import TaskStore


class TaskWorker:
    """Claims queued tasks atomically and records terminal outcomes."""

    def __init__(
        self, store: TaskStore, orchestrator: AIOrchestrator, *, worker_id: str | None = None,
    ) -> None:
        self.store = store
        self.orchestrator = orchestrator
        self.worker_id = worker_id or f"ai-worker-{uuid4().hex}"

    def run_task(self, task_id: str) -> dict[str, Any] | None:
        task = self.store.claim_task(task_id, worker_id=self.worker_id)
        if task is None:
            return None
        return self._execute(task)

    def run_once(self) -> dict[str, Any] | None:
        task = self.store.claim_task(worker_id=self.worker_id)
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
                task_id, "failed", error=type(exc).__name__, worker_id=self.worker_id
            )
            if failed is None:
                raise RuntimeError("claimed task could not be marked failed") from exc
            return failed
        completed = self.store.set_task_state(
            task_id, "succeeded", result=result.text, worker_id=self.worker_id
        )
        if completed is None:
            raise RuntimeError("claimed task could not be marked succeeded")
        return completed
