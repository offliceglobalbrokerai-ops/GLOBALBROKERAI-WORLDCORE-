"""Tests for deterministic bounded algorithm evolution proposals."""
import hashlib
import json

import pytest

from worldcore.kernel.algorithm_evolution import (
    AlgorithmEvolutionEngine, EvolutionProposalError, ParameterMutation,
)


def test_generates_deterministic_bounded_variants_without_mutating_base():
    base = {"optimizer": {"learning_rate": 0.1, "batch_size": 16}}
    mutations = (
        ParameterMutation("optimizer.learning_rate", 0.01, 0.01, 0.2),
        ParameterMutation("optimizer.batch_size", 8, 8, 64),
        ParameterMutation("optimizer.batch_size", 100, 8, 64),
    )
    # Duplicate paths are deliberately invalid, so test valid paths separately.
    mutations = mutations[:2]
    engine = AlgorithmEvolutionEngine()
    first = engine.propose(base_id="baseline", base_config=base, mutations=mutations)
    second = engine.propose(base_id="baseline", base_config=base, mutations=mutations)
    assert first == second
    assert first["generated"] == 2
    assert base["optimizer"]["learning_rate"] == 0.1
    assert first["proposals"][0]["config_sha256"]


def test_out_of_bounds_mutation_is_rejected_not_clamped():
    report = AlgorithmEvolutionEngine().propose(
        base_id="base", base_config={"limit": 5},
        mutations=(ParameterMutation("limit", 10, 0, 8),),
    )
    assert report["generated"] == 0
    assert report["rejected_by_bounds"] == 1


def test_nested_path_and_report_digest_are_valid():
    report = AlgorithmEvolutionEngine().propose(
        base_id="base", base_config={"a": {"b": 2}},
        mutations=(ParameterMutation("a.b", 1, 0, 4),),
    )
    assert report["proposals"][0]["config"]["a"]["b"] == 3
    body = dict(report)
    digest = body.pop("report_sha256")
    canonical = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    assert hashlib.sha256(canonical.encode()).hexdigest() == digest


def test_invalid_paths_and_non_numeric_parameters_are_rejected():
    with pytest.raises(ValueError, match="canonical dotted"):
        ParameterMutation("../x", 1, 0, 3)
    with pytest.raises(EvolutionProposalError, match="not finite numeric"):
        AlgorithmEvolutionEngine().propose(
            base_id="base", base_config={"enabled": True},
            mutations=(ParameterMutation("enabled", 1, 0, 3),),
        )


def test_duplicate_paths_and_mutation_limit_are_rejected():
    engine = AlgorithmEvolutionEngine(max_mutations=1)
    repeated = (
        ParameterMutation("x", 1, 0, 3),
        ParameterMutation("x", 2, 0, 3),
    )
    with pytest.raises(EvolutionProposalError, match="limit exceeded"):
        engine.propose(base_id="base", base_config={"x": 1}, mutations=repeated)
    with pytest.raises(EvolutionProposalError, match="only one mutation"):
        AlgorithmEvolutionEngine().propose(
            base_id="base", base_config={"x": 1},
            mutations=repeated,
        )


def test_missing_parameter_path_is_rejected():
    with pytest.raises(EvolutionProposalError, match="does not exist"):
        AlgorithmEvolutionEngine().propose(
            base_id="base", base_config={"x": 1},
            mutations=(ParameterMutation("y", 1, 0, 3),),
        )
