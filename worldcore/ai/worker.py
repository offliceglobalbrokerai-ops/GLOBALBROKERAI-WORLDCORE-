"""Explicitly invoked AI task worker; no background thread starts implicitly."""

from __future__ import annotations

from typing import Any

from worldcore.ai.orchestrator import AIOrchestrator, GenerationRequest
from worldcore.ai.providers import ProviderUnavailable
from worldcore.database import TaskStore


class TaskWorker:
    """Claims queued tasks atomically and records terminal outcomes."""

    def __init__(
        self, store: TaskStore, orchestrator: AIOrchestrator, *, lease_seconds: int = 300
    ) -> None:
        if not 1 <= lease_seconds <= 86_400:
            raise ValueError("lease_seconds must be between 1 and 86400")
        self.store = store
        self.orchestrator = orchestrator
        self.lease_seconds = lease_seconds

    def run_task(self, task_id: str) -> dict[str, Any] | None:
        task = self.store.claim_task(task_id, lease_seconds=self.lease_seconds)
        if task is None:
            return None
        return self._execute(task)

    def run_once(self) -> dict[str, Any] | None:
        task = self.store.claim_task(lease_seconds=self.lease_seconds)
        if task is None:
            return None
        return self._execute(task)

    def _execute(self, task: dict[str, Any]) -> dict[str, Any]:
        task_id = str(task["task_id"])
        lease_token = str(task["lease_token"])
        try:
            prompt = str(task["prompt"])
            provider = str(task["provider"])
            model = str(task["model"])
            subfunction_id = task.get("subfunction_id")
            if subfunction_id:
                # The handler registry checks live evidence before every dispatch.
                validated = self.orchestrator.execute_subfunction(
                    str(subfunction_id),
                    {"prompt": prompt, "provider": provider, "model": model},
                )
                prompt = str(validated["prompt"])
                provider = str(validated["provider"])
                model = str(validated["model"])
            result = self.orchestrator.generate(
                GenerationRequest(prompt=prompt, provider=provider, model=model)
            )
        except ProviderUnavailable as exc:
            retried = self.store.retry_task(
                task_id, error=type(exc).__name__, lease_token=lease_token
            )
            if retried is None:
                raise RuntimeError("claimed task could not be requeued") from exc
            return retried
        except Exception as exc:
            failed = self.store.set_task_state(
                task_id, "failed", error=type(exc).__name__, lease_token=lease_token
            )
            if failed is None:
                raise RuntimeError("claimed task could not be marked failed") from exc
            return failed
        completed = self.store.set_task_state(
            task_id, "succeeded", result=result.text, lease_token=lease_token
        )
        if completed is None:
            raise RuntimeError("claimed task could not be marked succeeded")
        return completed
