"""Safe adapter connecting trusted benchmarks to the evolution evidence ledger."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

from worldcore.ai.benchmark_harness import BenchmarkHarness, BenchmarkResult
from worldcore.ai.evolution_ledger import EvolutionLedger, Experiment, Measurement


@dataclass(frozen=True)
class EvolutionRunReceipt:
    benchmark: BenchmarkResult
    measurement: Measurement


def run_and_record_measurement(
    harness: BenchmarkHarness,
    ledger: EvolutionLedger,
    experiment: Experiment,
    *,
    owner_id: str,
    role: str,
    benchmark_id: str,
    run_id: str,
    commit_ref: str,
    payload: Mapping[str, Any],
    environment: Mapping[str, Any],
    correctness_passed: bool,
    security_passed: bool,
    iterations: int = 30,
    warmups: int = 3,
) -> EvolutionRunReceipt:
    """Run a registered benchmark and persist its evidence under the experiment owner.

    Correctness and security gate values must come from external test/security
    runs; this adapter never infers them from benchmark speed or output.
    """
    if not isinstance(role, str) or role not in {"baseline", "candidate", "replication"}:
        raise ValueError("role must be baseline, candidate, or replication")
    expected_commit = (
        experiment.baseline_commit if role == "baseline" else experiment.candidate_ref
    )
    if commit_ref != expected_commit:
        raise ValueError("commit_ref does not match the experiment role")
    if experiment.owner_id != owner_id:
        raise PermissionError("experiment owner mismatch")

    result = harness.run(
        benchmark_id, payload, iterations=iterations, warmups=warmups
    )
    measurement = ledger.record_measurement(
        experiment.experiment_id,
        owner_id=owner_id,
        role=role,
        run_id=run_id,
        commit_ref=commit_ref,
        metrics={
            "operations_per_second": result.operations_per_second,
            "median_latency_ms": result.median_latency_ms,
            "p95_latency_ms": result.p95_latency_ms,
            "peak_traced_bytes": result.peak_traced_bytes,
        },
        correctness_passed=correctness_passed,
        security_passed=security_passed,
        environment=environment,
    )
    return EvolutionRunReceipt(benchmark=result, measurement=measurement)
