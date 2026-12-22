"""Bounded in-process benchmark harness for explicitly registered trusted functions.

This harness accepts no source text, shell commands, module paths or remote code.
Only callbacks registered by trusted application code can be benchmarked.
"""
from __future__ import annotations

import hashlib
import json
import math
import statistics
import time
import tracemalloc
from dataclasses import dataclass
from threading import RLock
from typing import Any, Callable, Mapping


BenchmarkFunction = Callable[[Mapping[str, Any]], Any]


class BenchmarkError(RuntimeError):
    """Raised when a benchmark cannot be safely or reproducibly completed."""


@dataclass(frozen=True)
class BenchmarkResult:
    benchmark_id: str
    iterations: int
    warmups: int
    elapsed_seconds: float
    operations_per_second: float
    median_latency_ms: float
    p95_latency_ms: float
    peak_traced_bytes: int
    output_sha256: str


class BenchmarkHarness:
    """Run a bounded benchmark against a trusted, explicitly registered callback."""

    def __init__(
        self,
        *,
        max_iterations: int = 1000,
        max_warmups: int = 100,
    ) -> None:
        if isinstance(max_iterations, bool) or not isinstance(max_iterations, int) or not 1 <= max_iterations <= 100_000:
            raise ValueError("max_iterations must be between 1 and 100000")
        if isinstance(max_warmups, bool) or not isinstance(max_warmups, int) or not 0 <= max_warmups <= 10_000:
            raise ValueError("max_warmups must be between 0 and 10000")
        self.max_iterations = max_iterations
        self.max_warmups = max_warmups
        self._registry: dict[str, BenchmarkFunction] = {}
        self._lock = RLock()

    def register(self, benchmark_id: str, function: BenchmarkFunction) -> None:
        if not isinstance(benchmark_id, str) or not benchmark_id.strip() or len(benchmark_id) > 120:
            raise ValueError("benchmark_id must be a non-empty string of at most 120 characters")
        if not callable(function):
            raise TypeError("benchmark function must be callable")
        with self._lock:
            if benchmark_id in self._registry:
                raise ValueError("benchmark_id is already registered")
            self._registry[benchmark_id] = function

    @staticmethod
    def _output_digest(value: Any) -> str:
        try:
            encoded = json.dumps(
                value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
            ).encode("utf-8")
        except (TypeError, ValueError) as exc:
            raise BenchmarkError("benchmark output must be finite JSON-compatible data") from exc
        return hashlib.sha256(encoded).hexdigest()

    @staticmethod
    def _percentile_95(values: list[float]) -> float:
        ordered = sorted(values)
        index = max(0, math.ceil(0.95 * len(ordered)) - 1)
        return ordered[index]

    def run(
        self,
        benchmark_id: str,
        payload: Mapping[str, Any],
        *,
        iterations: int = 30,
        warmups: int = 3,
    ) -> BenchmarkResult:
        if not isinstance(benchmark_id, str) or not benchmark_id:
            raise ValueError("benchmark_id is required")
        if not isinstance(payload, Mapping):
            raise TypeError("payload must be a mapping")
        if isinstance(iterations, bool) or not isinstance(iterations, int) or not 1 <= iterations <= self.max_iterations:
            raise ValueError("iterations exceed the configured benchmark limit")
        if isinstance(warmups, bool) or not isinstance(warmups, int) or not 0 <= warmups <= self.max_warmups:
            raise ValueError("warmups exceed the configured benchmark limit")
        try:
            payload_snapshot = json.loads(json.dumps(
                dict(payload), ensure_ascii=False, sort_keys=True, allow_nan=False
            ))
        except (TypeError, ValueError) as exc:
            raise ValueError("payload must contain finite JSON-compatible data") from exc

        with self._lock:
            function = self._registry.get(benchmark_id)
            if function is None:
                raise KeyError("benchmark is not registered")
            was_tracing = tracemalloc.is_tracing()
            if was_tracing:
                raise BenchmarkError("another memory trace is active; benchmark is serialized")
            durations: list[float] = []
            expected_digest: str | None = None
            peak_bytes = 0
            tracemalloc.start()
            try:
                def invoke() -> Any:
                    isolated_payload = json.loads(json.dumps(
                        payload_snapshot, ensure_ascii=False, sort_keys=True, allow_nan=False
                    ))
                    return function(isolated_payload)

                for _ in range(warmups):
                    output = invoke()
                    digest = self._output_digest(output)
                    if expected_digest is None:
                        expected_digest = digest
                    elif digest != expected_digest:
                        raise BenchmarkError("benchmark output is not deterministic")
                for _ in range(iterations):
                    one_started = time.perf_counter_ns()
                    output = invoke()
                    duration = (time.perf_counter_ns() - one_started) / 1_000_000_000
                    digest = self._output_digest(output)
                    if expected_digest is None:
                        expected_digest = digest
                    elif digest != expected_digest:
                        raise BenchmarkError("benchmark output is not deterministic")
                    durations.append(duration)
                elapsed = sum(durations)
                _, peak_bytes = tracemalloc.get_traced_memory()
            finally:
                tracemalloc.stop()

        if expected_digest is None or elapsed <= 0:
            raise BenchmarkError("benchmark did not produce a measurable result")
        return BenchmarkResult(
            benchmark_id=benchmark_id,
            iterations=iterations,
            warmups=warmups,
            elapsed_seconds=elapsed,
            operations_per_second=iterations / elapsed,
            median_latency_ms=statistics.median(durations) * 1000,
            p95_latency_ms=self._percentile_95(durations) * 1000,
            peak_traced_bytes=peak_bytes,
            output_sha256=expected_digest,
        )
