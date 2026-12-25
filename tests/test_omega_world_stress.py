from __future__ import annotations

import tracemalloc

import pytest

from omega_world_test_x.stress import (
    MAX_ITERATIONS,
    MAX_WORKERS,
    run_registry_stress,
)
from worldcore.omega_function_registry import OmegaFunctionRegistry


def test_bounded_concurrent_registry_stress_reports_metrics():
    metrics = run_registry_stress(
        OmegaFunctionRegistry(), workers=8, iterations=64
    )

    assert metrics["iterations"] == 64
    assert 2 <= metrics["workers_observed"] <= 8
    assert metrics["throughput_per_second"] > 0
    assert metrics["latency_p50_ms"] >= 0
    assert metrics["latency_p95_ms"] >= metrics["latency_p50_ms"]
    assert metrics["latency_max_ms"] >= metrics["latency_p95_ms"]
    assert 0 < metrics["peak_traced_memory_bytes"] < 32 * 1024 * 1024
    assert metrics["tracemalloc_preexisting"] in (0, 1)


@pytest.mark.parametrize(
    ("workers", "iterations"),
    [
        (0, 10),
        (MAX_WORKERS + 1, 10),
        (1, 0),
        (1, MAX_ITERATIONS + 1),
    ],
)
def test_stress_harness_rejects_unbounded_resource_requests(workers, iterations):
    with pytest.raises(ValueError):
        run_registry_stress(
            OmegaFunctionRegistry(), workers=workers, iterations=iterations
        )


def test_stress_harness_caps_workers_to_available_iterations():
    metrics = run_registry_stress(
        OmegaFunctionRegistry(), workers=8, iterations=1
    )

    assert metrics["iterations"] == 1
    assert metrics["workers_observed"] == 1


def test_stress_harness_preserves_tracemalloc_owned_by_caller():
    was_tracing = tracemalloc.is_tracing()
    if not was_tracing:
        tracemalloc.start()
    try:
        metrics = run_registry_stress(
            OmegaFunctionRegistry(), workers=2, iterations=8
        )
        assert metrics["iterations"] == 8
        assert metrics["tracemalloc_preexisting"] == 1
        assert tracemalloc.is_tracing()
    finally:
        if not was_tracing:
            tracemalloc.stop()
