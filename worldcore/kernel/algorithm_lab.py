"""Bounded deterministic laboratory for comparing registered algorithms.

Candidates are trusted registered evaluators, never dynamically loaded source.
The lab records reproducible scores and evidence fingerprints; it does not
prove novelty, correctness outside supplied cases, or production suitability.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any


_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")


class AlgorithmLabError(ValueError):
    """Invalid experiment, candidate, score, or resource bound."""


@dataclass(frozen=True)
class EvaluationCase:
    case_id: str
    input: Mapping[str, Any]
    expected: Any


@dataclass(frozen=True)
class CandidateResult:
    candidate_id: str
    passed: int
    total: int
    score: float
    case_results: tuple[Mapping[str, Any], ...]


def _canonical(value: object) -> str:
    try:
        return json.dumps(value, sort_keys=True, separators=(",", ":"),
                          ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise AlgorithmLabError("experiment data must be finite JSON-compatible data") from exc


class AlgorithmLab:
    """Compare trusted deterministic candidate functions against fixed cases."""

    def __init__(self, *, max_candidates: int = 32, max_cases: int = 256) -> None:
        for name, value in (("max_candidates", max_candidates), ("max_cases", max_cases)):
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                raise ValueError(f"{name} must be a positive integer")
        self.max_candidates = max_candidates
        self.max_cases = max_cases
        self._candidates: dict[str, Callable[[Mapping[str, Any]], Any]] = {}

    def register(self, candidate_id: str,
                 evaluator: Callable[[Mapping[str, Any]], Any]) -> None:
        if not isinstance(candidate_id, str) or not _ID.fullmatch(candidate_id):
            raise AlgorithmLabError("candidate_id must be a canonical identifier")
        if not callable(evaluator):
            raise TypeError("evaluator must be callable")
        if candidate_id in self._candidates:
            raise AlgorithmLabError("candidate already registered")
        if len(self._candidates) >= self.max_candidates:
            raise AlgorithmLabError("candidate limit exceeded")
        self._candidates[candidate_id] = evaluator

    def run(self, *, experiment_id: str, cases: Sequence[EvaluationCase]) -> dict[str, Any]:
        if not isinstance(experiment_id, str) or not _ID.fullmatch(experiment_id):
            raise AlgorithmLabError("experiment_id must be a canonical identifier")
        if not isinstance(cases, (tuple, list)) or not cases:
            raise AlgorithmLabError("at least one evaluation case is required")
        if len(cases) > self.max_cases:
            raise AlgorithmLabError("case limit exceeded")

        seen: set[str] = set()
        normalized_cases: list[EvaluationCase] = []
        for case in cases:
            if not isinstance(case, EvaluationCase):
                raise AlgorithmLabError("all cases must be EvaluationCase instances")
            if not isinstance(case.case_id, str) or not _ID.fullmatch(case.case_id):
                raise AlgorithmLabError("case_id must be a canonical identifier")
            if case.case_id in seen:
                raise AlgorithmLabError("duplicate case_id")
            if not isinstance(case.input, Mapping):
                raise AlgorithmLabError("case input must be a mapping")
            _canonical({"input": dict(case.input), "expected": case.expected})
            seen.add(case.case_id)
            normalized_cases.append(case)

        if not self._candidates:
            raise AlgorithmLabError("no registered candidates")
        results: list[CandidateResult] = []
        for candidate_id in sorted(self._candidates):
            evaluator = self._candidates[candidate_id]
            case_results: list[Mapping[str, Any]] = []
            passed = 0
            for case in normalized_cases:
                try:
                    output = evaluator(dict(case.input))
                    _canonical(output)
                    ok = output == case.expected
                    error_type = None
                except Exception as exc:
                    output = None
                    ok = False
                    error_type = type(exc).__name__
                if ok:
                    passed += 1
                case_results.append({
                    "case_id": case.case_id,
                    "passed": ok,
                    "output": output,
                    **({"error_type": error_type} if error_type else {}),
                })
            score = passed / len(normalized_cases)
            if not math.isfinite(score):
                raise AlgorithmLabError("candidate score is not finite")
            results.append(CandidateResult(
                candidate_id, passed, len(normalized_cases), score, tuple(case_results)
            ))

        ranked = sorted(results, key=lambda item: (-item.score, item.candidate_id))
        report: dict[str, Any] = {
            "schema_version": 1,
            "experiment_id": experiment_id,
            "cases_sha256": hashlib.sha256(_canonical([
                {"case_id": case.case_id, "input": dict(case.input), "expected": case.expected}
                for case in normalized_cases
            ]).encode("utf-8")).hexdigest(),
            "ranking": [
                {"rank": rank, "candidate_id": item.candidate_id,
                 "passed": item.passed, "total": item.total, "score": item.score,
                 "case_results": list(item.case_results)}
                for rank, item in enumerate(ranked, start=1)
            ],
            "status": "completed",
            "limitations": [
                "registered trusted evaluators only; no dynamic source execution",
                "scores apply only to the supplied evaluation cases",
                "ranking does not establish algorithmic novelty or production safety",
            ],
        }
        report["report_sha256"] = hashlib.sha256(
            _canonical(report).encode("utf-8")
        ).hexdigest()
        return report
