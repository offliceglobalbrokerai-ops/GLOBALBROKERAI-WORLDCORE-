"""Adaptive batching accelerator for AI CORE ONE task workloads.

The accelerator reduces scheduler/serialization overhead by batching small
independent items into fewer typed tasks. It measures completed batches and
adapts future batch sizes. It does not create physical CPU/GPU capacity.
"""
from __future__ import annotations

from concurrent.futures import FIRST_COMPLETED, Future, wait
from dataclasses import dataclass
import math
from threading import Event
from time import monotonic
from typing import Any, Iterable, Sequence

from worldcore.ai.core_one import AICoreOne, CapacityError, TaskReceipt


@dataclass(frozen=True)
class AccelerationPlan:
    workload_kind: str
    worker_limit: int
    max_in_flight: int
    batch_size: int
    target_batch_seconds: float
    measured_items_per_second: float | None


@dataclass(frozen=True)
class AcceleratedBatchResult:
    plan: AccelerationPlan
    task_receipts: tuple[TaskReceipt, ...]
    batch_results: tuple[Any, ...]

    @property
    def batch_count(self) -> int:
        return len(self.batch_results)


class AdaptiveComputeAccelerator:
    """Measure task throughput and adapt batch size for repeated workloads."""

    _INITIAL_BATCH_SIZES = {
        "cpu": 1,
        "io": 8,
        "network": 16,
        "mixed": 4,
    }

    def __init__(
        self,
        *,
        max_batch_size: int = 64,
        target_batch_seconds: float = 0.02,
    ) -> None:
        if isinstance(max_batch_size, bool) or not isinstance(max_batch_size, int) or max_batch_size < 1:
            raise ValueError("max_batch_size must be a positive integer")
        if (
            isinstance(target_batch_seconds, bool)
            or not isinstance(target_batch_seconds, (int, float))
            or not math.isfinite(target_batch_seconds)
            or target_batch_seconds <= 0
        ):
            raise ValueError("target_batch_seconds must be a finite positive number")
        self.max_batch_size = max_batch_size
        self.target_batch_seconds = float(target_batch_seconds)
        self._throughput: dict[str, float] = {}

    def plan(
        self,
        core: AICoreOne,
        *,
        workload_kind: str = "mixed",
        payload_bytes_per_item: int = 0,
        node_id: str | None = None,
    ) -> AccelerationPlan:
        if workload_kind not in self._INITIAL_BATCH_SIZES:
            raise ValueError("workload_kind must be cpu, io, network, or mixed")
        if (isinstance(payload_bytes_per_item, bool)
                or not isinstance(payload_bytes_per_item, int)
                or payload_bytes_per_item < 0):
            raise ValueError("payload_bytes_per_item must be a non-negative integer")
        workers = max(1, core.max_workers)
        max_in_flight = max(1, min(core.max_pending, workers * 2))
        if node_id is not None:
            node = next(
                (item for item in core.snapshot()["nodes"] if item["node_id"] == node_id),
                None,
            )
            if node is not None:
                max_in_flight = min(
                    max_in_flight, node["max_pending"], node["max_workers"]
                )
        measured = self._throughput.get(workload_kind)
        if measured is None:
            batch_size = self._INITIAL_BATCH_SIZES[workload_kind]
        else:
            batch_size = max(1, int(measured * self.target_batch_seconds + 0.999))
        if workload_kind == "cpu":
            # Python threads do not guarantee CPU parallel speedup under the GIL.
            batch_size = 1
        if payload_bytes_per_item > 64 * 1024:
            batch_size = min(batch_size, 2)
        batch_size = min(self.max_batch_size, max(1, batch_size))
        return AccelerationPlan(
            workload_kind=workload_kind,
            worker_limit=workers,
            max_in_flight=max_in_flight,
            batch_size=batch_size,
            target_batch_seconds=self.target_batch_seconds,
            measured_items_per_second=measured,
        )

    def record_batch(self, workload_kind: str, item_count: int, elapsed_seconds: float) -> None:
        if workload_kind not in self._INITIAL_BATCH_SIZES:
            raise ValueError("unsupported workload_kind")
        if isinstance(item_count, bool) or not isinstance(item_count, int) or item_count < 1:
            raise ValueError("item_count must be a positive integer")
        if (
            isinstance(elapsed_seconds, bool)
            or not isinstance(elapsed_seconds, (int, float))
            or not math.isfinite(elapsed_seconds)
            or elapsed_seconds <= 0
        ):
            raise ValueError("elapsed_seconds must be a finite positive number")
        sample = item_count / elapsed_seconds
        previous = self._throughput.get(workload_kind)
        self._throughput[workload_kind] = sample if previous is None else (
            0.7 * previous + 0.3 * sample
        )

    def execute_batch(
        self,
        core: AICoreOne,
        capability: str,
        items: Sequence[Any] | Iterable[Any],
        *,
        workload_kind: str = "mixed",
        payload_bytes_per_item: int = 0,
        node_id: str | None = None,
    ) -> AcceleratedBatchResult:
        """Execute item batches through a registered handler accepting {items: [...]}.

        At most plan.max_in_flight tasks are outstanding. Results preserve input
        chunk order even when workers complete out of order.
        """
        materialized = list(items)
        if not materialized:
            plan = self.plan(
                core, workload_kind=workload_kind,
                payload_bytes_per_item=payload_bytes_per_item,
                node_id=node_id,
            )
            return AcceleratedBatchResult(plan, (), ())
        plan = self.plan(
            core,
            workload_kind=workload_kind,
            payload_bytes_per_item=payload_bytes_per_item,
            node_id=node_id,
        )
        chunks = [
            materialized[index:index + plan.batch_size]
            for index in range(0, len(materialized), plan.batch_size)
        ]
        results: list[Any] = [None] * len(chunks)
        receipts: list[TaskReceipt | None] = [None] * len(chunks)
        active: dict[Future[Any], tuple[int, float, Event]] = {}
        next_chunk = 0

        def collect_one() -> None:
            completed, _ = wait(tuple(active), return_when=FIRST_COMPLETED)
            for future in completed:
                index, started, released = active.pop(future)
                try:
                    results[index] = future.result()
                    if not released.wait(timeout=5):
                        raise RuntimeError("AI CORE ONE did not release a completed task slot")
                except BaseException:
                    for pending in active:
                        pending.cancel()
                    raise
                self.record_batch(
                    workload_kind, len(chunks[index]), max(1e-9, monotonic() - started)
                )

        while next_chunk < len(chunks) or active:
            while next_chunk < len(chunks) and len(active) < plan.max_in_flight:
                try:
                    receipt, future = core.submit(
                        capability,
                        {"items": chunks[next_chunk]},
                        node_id=node_id,
                    )
                except CapacityError:
                    if not active:
                        raise
                    break
                receipts[next_chunk] = receipt
                released = Event()
                # Core's release callback was registered first; this event is
                # set only after its queue slots have been returned.
                future.add_done_callback(lambda _done, event=released: event.set())
                active[future] = (next_chunk, monotonic(), released)
                next_chunk += 1
            if active:
                collect_one()

        return AcceleratedBatchResult(
            plan=plan,
            task_receipts=tuple(item for item in receipts if item is not None),
            batch_results=tuple(results),
        )

    def snapshot(self) -> dict[str, Any]:
        return {
            "max_batch_size": self.max_batch_size,
            "target_batch_seconds": self.target_batch_seconds,
            "measured_items_per_second": dict(self._throughput),
            "physical_compute_created": False,
        }
