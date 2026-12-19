"""Bounded experimental intelligence runner with repeatability evidence.

Only explicitly registered trusted evaluators run in-process. Cases are supplied
as finite JSON data; this module does not execute generated source or claim
general correctness, novelty, or production safety.
"""
from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any


_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_ALLOWED_TAGS = frozenset({"standard", "boundary", "adversarial"})


class ExperimentalIntelligenceError(ValueError):
    """Invalid experiment definition or exceeded resource bound."""


def _canonical(value: object) -> str:
    try:
        return json.dumps(value, sort_keys=True, separators=(",", ":"),
                          ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise ExperimentalIntelligenceError(
            "experiment evidence must be finite JSON-compatible data"
        ) from exc


@dataclass(frozen=True)
class ExperimentCase:
    case_id: str
    input: Mapping[str, Any]
    expected: Any
    tags: tuple[str, ...] = ("standard",)


@dataclass(frozen=True)
class _Trial:
    candidate_id: str
    trial: int
    passed: int
    total: int
    case_results: tuple[dict[str, Any], ...]


class ExperimentalIntelligenceEngine:
    """Run bounded repeated trials and create hash-linked experiment evidence."""

    def __init__(self, *, max_candidates: int = 16, max_cases: int = 128,
                 max_trials: int = 10) -> None:
        for name, value in (("max_candidates", max_candidates),
                            ("max_cases", max_cases), ("max_trials", max_trials)):
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                raise ValueError(f"{name} must be a positive integer")
        self.max_candidates = max_candidates
        self.max_cases = max_cases
        self.max_trials = max_trials
        self._candidates: dict[str, Callable[[Mapping[str, Any]], Any]] = {}

    def register(self, candidate_id: str,
                 evaluator: Callable[[Mapping[str, Any]], Any]) -> None:
        if not isinstance(candidate_id, str) or not _ID.fullmatch(candidate_id):
            raise ExperimentalIntelligenceError("candidate_id must be canonical")
        if not callable(evaluator):
            raise TypeError("evaluator must be callable")
        if candidate_id in self._candidates:
            raise ExperimentalIntelligenceError("candidate already registered")
        if len(self._candidates) >= self.max_candidates:
            raise ExperimentalIntelligenceError("candidate limit exceeded")
        self._candidates[candidate_id] = evaluator

    def run(self, *, experiment_id: str, hypothesis_id: str, plan_id: str,
            provenance: Sequence[str], cases: Sequence[ExperimentCase],
            trials: int = 3) -> dict[str, Any]:
        for name, value in (("experiment_id", experiment_id),
                            ("hypothesis_id", hypothesis_id), ("plan_id", plan_id)):
            if not isinstance(value, str) or not _ID.fullmatch(value):
                raise ExperimentalIntelligenceError(f"{name} must be canonical")
        if isinstance(trials, bool) or not isinstance(trials, int) or not 1 <= trials <= self.max_trials:
            raise ExperimentalIntelligenceError("trials must be within configured bounds")
        if not isinstance(provenance, (tuple, list)) or not provenance or any(
            not isinstance(item, str) or not item.strip() for item in provenance
        ):
            raise ExperimentalIntelligenceError("operator-supplied provenance is required")
        if not isinstance(cases, (tuple, list)) or not cases or len(cases) > self.max_cases:
            raise ExperimentalIntelligenceError("non-empty cases within configured bounds are required")
        if not self._candidates:
            raise ExperimentalIntelligenceError("no registered candidates")

        normalized: list[dict[str, Any]] = []
        seen: set[str] = set()
        for case in cases:
            if not isinstance(case, ExperimentCase):
                raise ExperimentalIntelligenceError("cases must be ExperimentCase instances")
            if not isinstance(case.case_id, str) or not _ID.fullmatch(case.case_id):
                raise ExperimentalIntelligenceError("case_id must be canonical")
            if case.case_id in seen:
                raise ExperimentalIntelligenceError("duplicate case_id")
            if not isinstance(case.input, Mapping):
                raise ExperimentalIntelligenceError("case input must be a mapping")
            tags = tuple(case.tags)
            if not tags or any(tag not in _ALLOWED_TAGS for tag in tags):
                raise ExperimentalIntelligenceError("case tags must be standard, boundary, or adversarial")
            record = {"case_id": case.case_id, "input": dict(case.input),
                      "expected": case.expected, "tags": list(tags)}
            _canonical(record)
            normalized.append(record)
            seen.add(case.case_id)

        trials_out: list[dict[str, Any]] = []
        for candidate_id in sorted(self._candidates):
            evaluator = self._candidates[candidate_id]
            for trial_no in range(1, trials + 1):
                case_results: list[dict[str, Any]] = []
                passed = 0
                for case in normalized:
                    try:
                        output = evaluator(dict(case["input"]))
                        _canonical(output)
                        ok = output == case["expected"]
                        result = {"case_id": case["case_id"], "passed": ok,
                                  "output": output, "tags": case["tags"]}
                    except Exception as exc:
                        ok = False
                        result = {"case_id": case["case_id"], "passed": False,
                                  "error_type": type(exc).__name__, "tags": case["tags"]}
                    passed += int(ok)
                    case_results.append(result)
                trials_out.append({"candidate_id": candidate_id, "trial": trial_no,
                                   "passed": passed, "total": len(normalized),
                                   "score": passed / len(normalized),
                                   "case_results": case_results})

        summary: list[dict[str, Any]] = []
        for candidate_id in sorted(self._candidates):
            rows = [row for row in trials_out if row["candidate_id"] == candidate_id]
            scores = [row["score"] for row in rows]
            summary.append({
                "candidate_id": candidate_id,
                "trials": len(rows),
                "mean_score": sum(scores) / len(scores),
                "min_score": min(scores),
                "max_score": max(scores),
                "stable": min(scores) == max(scores),
                "passed": sum(row["passed"] for row in rows),
                "total": sum(row["total"] for row in rows),
            })
        summary.sort(key=lambda row: (-row["mean_score"], row["candidate_id"]))

        case_digest = hashlib.sha256(_canonical(normalized).encode("utf-8")).hexdigest()
        events: list[dict[str, Any]] = []
        previous = "0" * 64
        for sequence, row in enumerate(trials_out, start=1):
            event = {"sequence": sequence, "type": "trial_completed",
                     "payload": row, "previous_sha256": previous}
            event["event_sha256"] = hashlib.sha256(_canonical(event).encode("utf-8")).hexdigest()
            previous = event["event_sha256"]
            events.append(event)

        report: dict[str, Any] = {
            "schema_version": 1,
            "experiment_id": experiment_id,
            "hypothesis_id": hypothesis_id,
            "plan_id": plan_id,
            "provenance": list(provenance),
            "cases_sha256": case_digest,
            "case_count": len(normalized),
            "tag_counts": {tag: sum(tag in case["tags"] for case in normalized)
                           for tag in sorted(_ALLOWED_TAGS)},
            "trial_count": len(trials_out),
            "ranking": summary,
            "trials": trials_out,
            "event_count": len(events),
            "events": events,
            "event_chain_sha256": previous,
            "limitations": [
                "evaluators are trusted in-process callables; no CPU, memory, time, or side-effect isolation",
                "boundary and adversarial cases are operator-supplied labels and inputs, not automatically generated",
                "provenance is operator-supplied and is not independently verified",
                "scores apply only to supplied cases and trials; they do not prove novelty or general correctness",
                "evidence is returned in memory and is not durable or cryptographically signed",
            ],
        }
        report["report_sha256"] = hashlib.sha256(_canonical(report).encode("utf-8")).hexdigest()
        return report
