"""Bounded, local-only OMEGA registry stress harness.

This harness exercises read-only registry access. It does not start services,
write project data, call external providers, or target a production endpoint.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Lock
from time import perf_counter
import tracemalloc
from typing import Any

MAX_WORKERS = 16
MAX_ITERATIONS = 2000


def run_registry_stress(
    registry: Any, *, workers: int = 8, iterations: int = 512
) -> dict[str, int | float]:
    """Measure bounded concurrent read-only registry lookups."""
    if isinstance(workers, bool) or not isinstance(workers, int) or not 1 <= workers <= MAX_WORKERS:
        raise ValueError(f"workers must be between 1 and {MAX_WORKERS}")
    if isinstance(iterations, bool) or not isinstance(iterations, int) or not 1 <= iterations <= MAX_ITERATIONS:
        raise ValueError(f"iterations must be between 1 and {MAX_ITERATIONS}")

    lock = Lock()
    effective_workers = min(workers, iterations)
    start_barrier = Barrier(effective_workers)
    active = 0
    peak_active = 0
    latencies: list[float] = []

    def lookup(index: int) -> int:
        nonlocal active, peak_active
        with lock:
            active += 1
            peak_active = max(peak_active, active)
        started = None
        try:
            if index < effective_workers:
                start_barrier.wait(timeout=5)
            started = perf_counter()
            sequence = (index % 100) + 1
            item = registry.get_subfunction(f"pico.omega.central_brain.{sequence:03d}")
            if item is None or item["sequence"] != sequence:
                raise AssertionError(f"Registry lookup failed for sequence {sequence}")
            return sequence
        finally:
            elapsed = perf_counter() - started if started is not None else 0.0
            with lock:
                latencies.append(elapsed)
                active -= 1

    tracing_was_active = tracemalloc.is_tracing()
    baseline_peak = 0
    if tracing_was_active:
        _, baseline_peak = tracemalloc.get_traced_memory()
    else:
        tracemalloc.start()

    started = perf_counter()
    try:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            results = list(pool.map(lookup, range(iterations)))
        elapsed = perf_counter() - started
        _, peak_memory = tracemalloc.get_traced_memory()
        # If another component owns tracemalloc, report only growth beyond its
        # pre-existing peak and leave its tracing session untouched.
        if tracing_was_active:
            peak_memory = max(0, peak_memory - baseline_peak)
    finally:
        if not tracing_was_active:
            tracemalloc.stop()

    if len(results) != iterations or any(not 1 <= value <= 100 for value in results):
        raise AssertionError("Stress run returned incomplete or invalid lookup results")
    ordered = sorted(latencies)
    p50 = ordered[int((len(ordered) - 1) * 0.50)]
    p95 = ordered[int((len(ordered) - 1) * 0.95)]
    return {
        "workers_requested": workers,
        "workers_observed": peak_active,
        "iterations": iterations,
        "duration_seconds": round(elapsed, 6),
        "throughput_per_second": round(iterations / elapsed, 2) if elapsed else 0.0,
        "latency_p50_ms": round(p50 * 1000, 4),
        "latency_p95_ms": round(p95 * 1000, 4),
        "latency_max_ms": round(max(latencies) * 1000, 4),
        "peak_traced_memory_bytes": peak_memory,
    }
