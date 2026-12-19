"""Explicitly invoked AI task worker; no background thread starts implicitly."""

from __future__ import annotations

from threading import Event, Thread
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
        self.lease_seconds = 900

    def run_task(self, task_id: str) -> dict[str, Any] | None:
        task = self.store.claim_task(task_id, worker_id=self.worker_id, lease_seconds=self.lease_seconds)
        if task is None:
            return None
        return self._execute(task)

    def run_once(self) -> dict[str, Any] | None:
        task = self.store.claim_task(worker_id=self.worker_id, lease_seconds=self.lease_seconds)
        if task is None:
            return None
        return self._execute(task)

    def _execute(self, task: dict[str, Any]) -> dict[str, Any]:
        task_id = str(task["task_id"])
        stop_heartbeat = Event()
        lease_lost = Event()

        def maintain_lease() -> None:
            interval = max(10, self.lease_seconds // 3)
            while not stop_heartbeat.wait(interval):
                try:
                    renewed = self.store.renew_task_lease(
                        task_id, worker_id=self.worker_id,
                        lease_seconds=self.lease_seconds,
                    )
                except Exception:
                    lease_lost.set()
                    return
                if renewed is None:
                    lease_lost.set()
                    return

        heartbeat = Thread(
            target=maintain_lease, name=f"task-lease-{task_id[:8]}", daemon=True,
        )
        heartbeat.start()
        try:
            result = self.orchestrator.generate(
                GenerationRequest(
                    prompt=str(task["prompt"]),
                    provider=str(task["provider"]),
                    model=str(task["model"]),
                )
            )
            if lease_lost.is_set():
                raise RuntimeError("task lease was lost during provider execution")
        except Exception as exc:
            failed = self.store.set_task_state(
                task_id, "failed", error=type(exc).__name__,
                worker_id=self.worker_id,
            )
            if failed is None:
                raise RuntimeError("claimed task lease was lost before failure could be recorded") from exc
            return failed
        finally:
            stop_heartbeat.set()
            heartbeat.join(timeout=2)

        completed = self.store.set_task_state(
            task_id, "succeeded", result=result.text, worker_id=self.worker_id
        )
        if completed is None:
            raise RuntimeError("claimed task lease was lost before success could be recorded")
        return completed
