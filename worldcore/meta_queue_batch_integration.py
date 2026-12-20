"""Connect the durable META queue to the checkpointed batch engine.

A queue job is acknowledged only after the batch engine confirms a unique commit
or an identical persisted replay. A crash between those steps is safe: replay is
idempotent at the batch engine's record_id boundary.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from threading import Lock
from typing import Any
from uuid import uuid4

from worldcore.meta_parallel_batch import MetaParallelBatchEngine
from worldcore.meta_parallel_recovery_queue import (
    MetaParallelRecoveryQueue,
    MetaQueueError,
)


class MetaQueueBatchIntegrationError(ValueError):
    """Raised for invalid queue-to-batch integration configuration."""


class MetaQueueBatchIntegration:
    """Drain durable queue jobs into the META batch engine with safe replay."""

    def __init__(
        self,
        queue: MetaParallelRecoveryQueue,
        batch: MetaParallelBatchEngine,
        *,
        workers: int = 4,
        lease_seconds: int = 300,
        validator: MetaParallelValidationMatrix | None = None,
    ) -> None:
        if not isinstance(workers, int) or not 1 <= workers <= 64:
            raise MetaQueueBatchIntegrationError("workers must be between 1 and 64")
        if not isinstance(lease_seconds, int) or lease_seconds < 1:
            raise MetaQueueBatchIntegrationError("lease_seconds must be positive")
        self.queue = queue
        self.batch = batch
        self.workers = workers
        self.lease_seconds = lease_seconds
        self.validator = validator or MetaParallelValidationMatrix()
        self._run_id = uuid4().hex

    def _process_one(self, worker_number: int) -> dict[str, Any] | None:
        worker_id = f"meta-integrator-{self._run_id}-{worker_number}"
        job = self.queue.claim_next(worker_id, lease_seconds=self.lease_seconds)
        if job is None:
            return None
        job_id = job["job_id"]
        try:
            validation = self.validator.validate(job["payload"])
            if not validation["valid"]:
                stored = self.validator.quarantine(
                    job["payload"], validation["findings"]
                )
                rejected = self.queue.reject(
                    job_id, worker_id,
                    "META_VALIDATION_FAILED:" + ",".join(
                        finding["code"] for finding in validation["findings"]
                    ),
                )
                return {
                    "job_id": job_id,
                    "outcome": "quarantined" if rejected else "ownership_lost",
                    "quarantine_record_id": stored["record_id"],
                    "validation_findings": validation["findings"],
                }
            result = self.batch.ingest([job["payload"]], workers=1)
            committed = result["committed_unique_records"]
            duplicates = result["duplicate_records"]
            rejected = result["rejected_records"]
            if rejected or (committed + duplicates) != 1:
                reason = (
                    result.get("errors") or
                    [{"code": "BATCH_RESULT_NOT_ACKNOWLEDGEABLE"}]
                )[0]
                status = self.queue.fail(job_id, worker_id, str(reason))
                return {
                    "job_id": job_id, "outcome": status,
                    "batch_committed": committed, "batch_duplicates": duplicates,
                }
            if not self.queue.complete(job_id, worker_id):
                # The durable batch write remains safe; a later queue replay is
                # idempotent and can complete the acknowledgement.
                return {
                    "job_id": job_id, "outcome": "acknowledgement_pending",
                    "batch_committed": committed, "batch_duplicates": duplicates,
                }
            return {
                "job_id": job_id,
                "outcome": "committed" if committed else "duplicate_replay",
                "batch_committed": committed,
                "batch_duplicates": duplicates,
            }
        except Exception as exc:
            try:
                status = self.queue.fail(job_id, worker_id, str(exc))
            except MetaQueueError:
                status = "ownership_lost"
            return {"job_id": job_id, "outcome": status, "error": str(exc)[:1000]}

    def drain(self, *, max_jobs: int = 10_000,
              recover_expired: bool = True) -> dict[str, Any]:
        if not isinstance(max_jobs, int) or max_jobs < 0:
            raise MetaQueueBatchIntegrationError("max_jobs must be non-negative")
        recovery = (
            self.queue.recover_expired() if recover_expired
            else {"requeued": 0, "dead_letter": 0}
        )
        outcomes: list[dict[str, Any]] = []
        # A shared reservation counter enforces max_jobs across all workers.
        budget_lock = Lock()
        remaining = max_jobs

        def worker_loop(worker_number: int) -> list[dict[str, Any]]:
            nonlocal remaining
            local: list[dict[str, Any]] = []
            while True:
                with budget_lock:
                    if remaining <= 0:
                        break
                    remaining -= 1
                item = self._process_one(worker_number)
                if item is None:
                    break
                local.append(item)
            return local

        if max_jobs and self.workers == 1:
            outcomes.extend(worker_loop(0))
        elif max_jobs:
            with ThreadPoolExecutor(max_workers=self.workers) as pool:
                futures = [pool.submit(worker_loop, index)
                           for index in range(self.workers)]
                for future in as_completed(futures):
                    outcomes.extend(future.result())
        counts: dict[str, int] = {}
        for item in outcomes:
            counts[item["outcome"]] = counts.get(item["outcome"], 0) + 1
        return {
            "processed_jobs": len(outcomes),
            "outcomes": counts,
            "job_results": outcomes,
            "recovery": recovery,
            "queue_status": self.queue.status(),
            "batch_status": self.batch.status(),
            "checkpoint_verification": self.batch.verify_checkpoints(),
            "quarantine_status": self.validator.quarantine_status(),
            "legal_content_verified": False,
        }
