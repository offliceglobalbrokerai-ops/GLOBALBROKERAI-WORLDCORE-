"""Bounded controller for evidence-based algorithm improvement experiments.

The controller compares explicitly registered candidate evaluators against a
baseline on generated inputs scored by an operator-supplied trusted oracle.
It does not generate executable code or isolate evaluator/oracle execution.
"""
from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from worldcore.kernel.adversarial_case_generator import AdversarialCaseGenerator
from worldcore.kernel.experimental_intelligence import (
    ExperimentCase, ExperimentalIntelligenceEngine,
)


class ImprovementControllerError(ValueError):
    """Invalid improvement experiment configuration or result."""


_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")


def _canonical(value: object) -> str:
    try:
        return json.dumps(value, sort_keys=True, separators=(",", ":"),
                          ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise ImprovementControllerError("controller evidence must be finite JSON data") from exc


class AutonomousImprovementController:
    """Compare candidate algorithms with a baseline using bounded reproducible trials."""

    def __init__(self, *, generator: AdversarialCaseGenerator,
                 engine: ExperimentalIntelligenceEngine,
                 min_improvement: float = 0.01) -> None:
        if not isinstance(generator, AdversarialCaseGenerator):
            raise TypeError("generator must be an AdversarialCaseGenerator")
        if not isinstance(engine, ExperimentalIntelligenceEngine):
            raise TypeError("engine must be an ExperimentalIntelligenceEngine")
        if isinstance(min_improvement, bool) or not isinstance(min_improvement, (int, float)):
            raise ValueError("min_improvement must be a finite number in [0, 1]")
        if not 0 <= min_improvement <= 1:
            raise ValueError("min_improvement must be in [0, 1]")
        self.generator = generator
        self.engine = engine
        self.min_improvement = float(min_improvement)

    def evaluate(self, *, experiment_id: str, hypothesis_id: str, plan_id: str,
                 baseline_candidate_id: str,
                 seeds: Sequence[Mapping[str, Any]],
                 oracle: Callable[[Mapping[str, Any]], Any],
                 provenance: Sequence[str], trials: int = 3) -> dict[str, Any]:
        for name, value in (("experiment_id", experiment_id),
                            ("hypothesis_id", hypothesis_id), ("plan_id", plan_id),
                            ("baseline_candidate_id", baseline_candidate_id)):
            if not isinstance(value, str) or not _ID.fullmatch(value):
                raise ImprovementControllerError(f"{name} must be canonical")
        if not callable(oracle):
            raise ImprovementControllerError("a trusted operator-supplied oracle is required")
        if baseline_candidate_id not in self.engine._candidates:
            raise ImprovementControllerError("baseline candidate is not registered")

        generated = self.generator.generate(
            hypothesis_id=hypothesis_id, plan_id=plan_id, seeds=seeds
        )
        cases: list[ExperimentCase] = []
        for generated_case in generated["cases"]:
            wrapped_input = {"value": generated_case["input"]}
            try:
                expected = oracle(dict(wrapped_input))
                _canonical(expected)
            except Exception as exc:
                raise ImprovementControllerError(
                    f"oracle failed for {generated_case['case_id']}: {type(exc).__name__}"
                ) from exc
            cases.append(ExperimentCase(
                case_id=generated_case["case_id"],
                input=wrapped_input,
                expected=expected,
                tags=(generated_case["tag"] if generated_case["tag"] in
                      {"standard", "boundary", "adversarial"} else
                      ("adversarial" if generated_case["tag"].startswith("adversarial")
                       else "boundary"),),
            ))

        report = self.engine.run(
            experiment_id=experiment_id, hypothesis_id=hypothesis_id,
            plan_id=plan_id, provenance=provenance, cases=cases, trials=trials,
        )
        ranking = report["ranking"]
        by_id = {row["candidate_id"]: row for row in ranking}
        baseline = by_id[baseline_candidate_id]
        best = ranking[0]
        improvement = best["mean_score"] - baseline["mean_score"]
        qualifies = (
            best["candidate_id"] != baseline_candidate_id
            and best["stable"] is True
            and best["mean_score"] >= baseline["mean_score"] + self.min_improvement
        )
        result: dict[str, Any] = {
            "schema_version": 1,
            "experiment_id": experiment_id,
            "generated_case_count": generated["case_count"],
            "generated_cases_sha256": generated["report_sha256"],
            "baseline_candidate_id": baseline_candidate_id,
            "baseline_mean_score": baseline["mean_score"],
            "best_candidate_id": best["candidate_id"],
            "best_mean_score": best["mean_score"],
            "measured_improvement": improvement,
            "minimum_required_improvement": self.min_improvement,
            "stable_winner": best["stable"],
            "decision": "improvement_candidate" if qualifies else "no_proven_improvement",
            "experiment_report_sha256": report["report_sha256"],
            "limitations": [
                "oracle and candidate evaluators execute as trusted in-process callables",
                "the oracle defines expected behavior and is not independently validated",
                "generated cases are bounded mutations, not exhaustive fuzz coverage",
                "a score improvement applies only to these generated cases and trial settings",
                "a passing result is not production approval and does not prove general superiority",
            ],
        }
        result["result_sha256"] = hashlib.sha256(
            _canonical(result).encode("utf-8")
        ).hexdigest()
        return result
