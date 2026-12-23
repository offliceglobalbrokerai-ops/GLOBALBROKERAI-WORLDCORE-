"""Explicitly invoked AI task worker; no background thread starts implicitly."""

from __future__ import annotations

from threading import Event, Thread
from typing import Any

from worldcore.ai.orchestrator import AIOrchestrator, GenerationRequest
from worldcore.database import TaskStore


class TaskWorker:
    """Claims queued tasks atomically and records terminal outcomes."""

    def __init__(
        self, store: TaskStore, orchestrator: AIOrchestrator,
        *, lease_timeout_seconds: int = 900,
    ) -> None:
        if type(lease_timeout_seconds) is not int or not 1 <= lease_timeout_seconds <= 604800:
            raise ValueError("lease_timeout_seconds must be between 1 and 604800")
        self.store = store
        self.orchestrator = orchestrator
        self.lease_timeout_seconds = lease_timeout_seconds

    def run_task(
        self, task_id: str, *, tenant_id: str | None = None
    ) -> dict[str, Any] | None:
        task = self.store.claim_task(task_id, tenant_id=tenant_id)
        if task is None:
            return None
        return self._execute(task)

    def run_once(self) -> dict[str, Any] | None:
        task = self.store.claim_task()
        if task is None:
            return None
        return self._execute(task)

    def recover_stale_tasks(self, stale_after_seconds: int | None = None) -> int:
        """Recover leases using the same timeout that governs worker heartbeats."""
        age = self.lease_timeout_seconds if stale_after_seconds is None else stale_after_seconds
        return self.store.recover_stale_tasks(age)

    def _execute(self, task: dict[str, Any]) -> dict[str, Any]:
        task_id = str(task["task_id"])
        claim_token = str(task["claim_token"])
        stop_heartbeat = Event()
        lease_lost = Event()
        heartbeat_interval = max(0.1, self.lease_timeout_seconds / 3)

        def renew_lease() -> None:
            while not stop_heartbeat.wait(heartbeat_interval):
                try:
                    if not self.store.renew_task_lease(
                        task_id, claim_token,
                        lease_timeout_seconds=self.lease_timeout_seconds,
                    ):
                        lease_lost.set()
                        return
                except Exception:
                    lease_lost.set()
                    return

        heartbeat = Thread(
            target=renew_lease,
            name=f"worldcore-lease-{task_id[:8]}",
            daemon=True,
        )
        heartbeat.start()
        result = None
        failure = None
        try:
            result = self.orchestrator.generate(
                GenerationRequest(
                    prompt=str(task["prompt"]),
                    provider=str(task["provider"]),
                    model=str(task["model"]),
                )
            )
        except Exception as exc:
            failure = exc
        finally:
            stop_heartbeat.set()
            heartbeat.join(timeout=min(heartbeat_interval + 1, 5.0))
            # A heartbeat call can block in storage I/O. If its thread has not
            # exited, lease ownership is uncertain and completion must fail closed.
            if heartbeat.is_alive():
                lease_lost.set()

        if lease_lost.is_set():
            raise RuntimeError("task lease was lost before completion") from failure
        if failure is not None:
            failed = self.store.set_task_state(
                task_id, "failed", error=type(failure).__name__, claim_token=claim_token,
                lease_timeout_seconds=self.lease_timeout_seconds,
            )
            if failed is None:
                raise RuntimeError("claimed task could not be marked failed") from failure
            return failed

        completed = self.store.set_task_state(
            task_id, "succeeded", result=result.text, claim_token=claim_token,
            lease_timeout_seconds=self.lease_timeout_seconds,
        )
        if completed is None:
            raise RuntimeError("claimed task could not be marked succeeded")
        return completed
