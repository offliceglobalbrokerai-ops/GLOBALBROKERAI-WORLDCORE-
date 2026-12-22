import pytest
import tracemalloc

from worldcore.ai.benchmark_harness import BenchmarkError, BenchmarkHarness


def test_registered_benchmark_returns_latency_throughput_and_memory_metrics():
    harness = BenchmarkHarness(max_iterations=20, max_warmups=5)
    harness.register("sum", lambda payload: {"result": sum(payload["values"])})
    result = harness.run("sum", {"values": [1, 2, 3]}, iterations=5, warmups=2)

    assert result.benchmark_id == "sum"
    assert result.iterations == 5
    assert result.warmups == 2
    assert result.operations_per_second > 0
    assert result.median_latency_ms >= 0
    assert result.p95_latency_ms >= result.median_latency_ms
    assert result.peak_traced_bytes > 0
    assert len(result.output_sha256) == 64
    assert not tracemalloc.is_tracing()


def test_benchmark_payload_is_fresh_for_every_iteration():
    harness = BenchmarkHarness(max_iterations=5, max_warmups=2)

    def mutating(payload):
        payload["counter"] += 1
        return {"counter": payload["counter"]}

    harness.register("mutating", mutating)
    result = harness.run("mutating", {"counter": 0}, iterations=4, warmups=2)
    assert result.output_sha256


def test_unregistered_benchmark_is_never_executed():
    harness = BenchmarkHarness()
    with pytest.raises(KeyError, match="not registered"):
        harness.run("untrusted-source", {}, iterations=1, warmups=0)


def test_duplicate_benchmark_registration_is_rejected():
    harness = BenchmarkHarness()
    harness.register("fixed", lambda payload: payload)
    with pytest.raises(ValueError, match="already registered"):
        harness.register("fixed", lambda payload: payload)


def test_non_deterministic_output_fails_closed():
    harness = BenchmarkHarness(max_iterations=10, max_warmups=0)
    state = {"value": 0}

    def unstable(_payload):
        state["value"] += 1
        return {"value": state["value"]}

    harness.register("unstable", unstable)
    with pytest.raises(BenchmarkError, match="not deterministic"):
        harness.run("unstable", {}, iterations=3, warmups=0)
    assert not tracemalloc.is_tracing()


@pytest.mark.parametrize(
    ("iterations", "warmups"),
    [(0, 0), (11, 0), (1, -1), (1, 4)],
)
def test_iteration_and_warmup_limits_are_enforced(iterations, warmups):
    harness = BenchmarkHarness(max_iterations=10, max_warmups=3)
    harness.register("fixed", lambda payload: {"ok": True})
    with pytest.raises(ValueError):
        harness.run("fixed", {}, iterations=iterations, warmups=warmups)


def test_non_json_or_non_finite_data_is_rejected():
    harness = BenchmarkHarness()
    harness.register("bad-output", lambda payload: {"not_json": object()})
    with pytest.raises(BenchmarkError, match="JSON-compatible"):
        harness.run("bad-output", {}, iterations=1, warmups=0)
    with pytest.raises(ValueError, match="finite JSON-compatible"):
        harness.run("bad-output", {"number": float("nan")}, iterations=1, warmups=0)
    assert not tracemalloc.is_tracing()
