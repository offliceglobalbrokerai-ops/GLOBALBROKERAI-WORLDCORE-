import pytest

from worldcore.ai.benchmark_harness import BenchmarkHarness
from worldcore.ai.evolution_ledger import EvolutionLedger
from worldcore.ai.evolution_runner import run_and_record_measurement


def test_trusted_benchmark_is_recorded_as_structured_evolution_evidence(tmp_path):
    ledger = EvolutionLedger(tmp_path / "evolution.db")
    experiment = ledger.create_experiment(
        owner_id="owner-1", component="compute", hypothesis="Improve throughput.",
        baseline_commit="base-sha", candidate_ref="candidate-sha",
        target_metric="operations_per_second", direction="higher",
    )
    harness = BenchmarkHarness(max_iterations=5, max_warmups=1)
    harness.register("sum", lambda payload: {"result": sum(payload["values"])})

    receipt = run_and_record_measurement(
        harness, ledger, experiment,
        owner_id="owner-1", role="baseline", benchmark_id="sum",
        run_id="baseline-run", commit_ref="base-sha",
        payload={"values": [2, 3]},
        environment={"python": "3.11", "cpu": "test", "workload": "sum-v1"},
        correctness_passed=True, security_passed=True,
        iterations=3, warmups=1,
    )

    assert receipt.measurement.role == "baseline"
    assert receipt.measurement.metrics["operations_per_second"] > 0
    assert receipt.measurement.metrics["median_latency_ms"] >= 0
    assert receipt.measurement.metrics["p95_latency_ms"] >= 0
    assert receipt.measurement.metrics["peak_traced_bytes"] > 0
    assert receipt.benchmark.output_sha256


def test_runner_rejects_commit_mismatch_before_running_benchmark(tmp_path):
    ledger = EvolutionLedger(tmp_path / "evolution.db")
    experiment = ledger.create_experiment(
        owner_id="owner-1", component="compute", hypothesis="Improve throughput.",
        baseline_commit="base-sha", candidate_ref="candidate-sha",
        target_metric="operations_per_second",
    )
    harness = BenchmarkHarness()
    called = []
    harness.register("tracked", lambda payload: called.append(True) or {"ok": True})

    with pytest.raises(ValueError, match="does not match"):
        run_and_record_measurement(
            harness, ledger, experiment,
            owner_id="owner-1", role="baseline", benchmark_id="tracked",
            run_id="bad-run", commit_ref="wrong-sha", payload={},
            environment={"workload": "fixed"},
            correctness_passed=True, security_passed=True,
            iterations=1, warmups=0,
        )
    assert called == []


def test_runner_enforces_experiment_owner(tmp_path):
    ledger = EvolutionLedger(tmp_path / "evolution.db")
    experiment = ledger.create_experiment(
        owner_id="owner-1", component="compute", hypothesis="Improve throughput.",
        baseline_commit="base-sha", candidate_ref="candidate-sha",
        target_metric="operations_per_second",
    )
    harness = BenchmarkHarness()
    harness.register("tracked", lambda payload: {"ok": True})
    with pytest.raises(PermissionError, match="owner mismatch"):
        run_and_record_measurement(
            harness, ledger, experiment,
            owner_id="other-owner", role="baseline", benchmark_id="tracked",
            run_id="foreign-run", commit_ref="base-sha", payload={},
            environment={"workload": "fixed"},
            correctness_passed=True, security_passed=True,
            iterations=1, warmups=0,
        )
