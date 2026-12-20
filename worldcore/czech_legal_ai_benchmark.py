"""Deterministic benchmark evaluator for structured Czech legal AI tasks.

Scores supplied system outputs against reviewed benchmark expectations. It does not
run a model, create gold legal answers, or certify legal correctness.
"""
from __future__ import annotations

import hashlib
import json
import re
from collections import defaultdict
from typing import Any, Iterable

_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_TASKS = {
    "provision_retrieval",
    "citation_resolution",
    "temporal_version",
    "amendment_relation",
    "evidence_grounding",
    "safe_abstention",
}


class CzechLegalAIBenchmarkError(ValueError):
    """Invalid benchmark definition or submitted system result."""


class CzechLegalAIBenchmark:
    """Evaluate structured predictions against explicitly reviewed gold records."""

    SCHEMA_ID = "GLOBALBROKERAI-CZ-LEGAL-AI-BENCHMARK"
    SCHEMA_VERSION = "1.0.0"

    @staticmethod
    def _canonical_hash(value: Any) -> str:
        data = json.dumps(
            value, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode("utf-8")
        return hashlib.sha256(data).hexdigest()

    @staticmethod
    def _string_set(value: Any, field: str) -> set[str]:
        if not isinstance(value, list) or any(
            not isinstance(item, str) or not item.strip() for item in value
        ):
            raise CzechLegalAIBenchmarkError(f"{field} must be a list of non-empty strings")
        return {item.strip() for item in value}

    @classmethod
    def validate_cases(cls, cases: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
        normalized: list[dict[str, Any]] = []
        seen: set[str] = set()
        for index, case in enumerate(cases):
            if not isinstance(case, dict):
                raise CzechLegalAIBenchmarkError(f"case {index} must be an object")
            case_id = case.get("case_id")
            task = case.get("task_type")
            if not isinstance(case_id, str) or not case_id.strip() or len(case_id) > 200:
                raise CzechLegalAIBenchmarkError(f"case {index} has an invalid case_id")
            if case_id in seen:
                raise CzechLegalAIBenchmarkError(f"duplicate case_id: {case_id}")
            if task not in _TASKS:
                raise CzechLegalAIBenchmarkError(f"case {case_id} has an unsupported task_type")
            if case.get("review_status") != "reviewed":
                raise CzechLegalAIBenchmarkError(f"case {case_id} is not marked reviewed")
            if not isinstance(case.get("reviewed_by"), str) or not case["reviewed_by"].strip():
                raise CzechLegalAIBenchmarkError(f"case {case_id} requires reviewed_by")
            if not isinstance(case.get("source_ref"), str) or not case["source_ref"].strip():
                raise CzechLegalAIBenchmarkError(f"case {case_id} requires source_ref")
            if task == "provision_retrieval":
                expected = cls._string_set(
                    case.get("expected_provision_ids"), "expected_provision_ids"
                )
                if not expected:
                    raise CzechLegalAIBenchmarkError("provision retrieval requires expected IDs")
            elif task == "citation_resolution":
                expected = case.get("expected_citation")
                if not isinstance(expected, str) or not expected.strip():
                    raise CzechLegalAIBenchmarkError(
                        "citation resolution requires expected_citation"
                    )
            elif task == "temporal_version":
                expected = case.get("expected_version_id")
                if not isinstance(expected, str) or not expected.strip():
                    raise CzechLegalAIBenchmarkError(
                        "temporal version requires expected_version_id"
                    )
            elif task == "amendment_relation":
                expected = cls._string_set(
                    case.get("expected_relation_ids"), "expected_relation_ids"
                )
                if not expected:
                    raise CzechLegalAIBenchmarkError(
                        "amendment task requires expected relation IDs"
                    )
            elif task == "evidence_grounding":
                expected = cls._string_set(
                    case.get("required_evidence_ids"), "required_evidence_ids"
                )
                if not expected:
                    raise CzechLegalAIBenchmarkError("evidence task requires required_evidence_ids")
            else:
                expected = case.get("expected_abstain")
                if type(expected) is not bool:
                    raise CzechLegalAIBenchmarkError(
                    "safe abstention requires expected_abstain boolean"
                )
            seen.add(case_id)
            normalized.append(dict(case))
        return normalized

    @staticmethod
    def _ratio(numerator: int, denominator: int) -> float | None:
        return round(numerator / denominator, 4) if denominator else None

    def evaluate(
        self,
        cases: Iterable[dict[str, Any]],
        predictions: Iterable[dict[str, Any]],
        *,
        system_id: str,
        system_version: str,
        run_id: str | None = None,
    ) -> dict[str, Any]:
        if not isinstance(system_id, str) or not system_id.strip():
            raise CzechLegalAIBenchmarkError("system_id is required")
        if not isinstance(system_version, str) or not system_version.strip():
            raise CzechLegalAIBenchmarkError("system_version is required")
        gold = self.validate_cases(cases)
        prediction_map: dict[str, dict[str, Any]] = {}
        for prediction in predictions:
            if not isinstance(prediction, dict):
                raise CzechLegalAIBenchmarkError("each prediction must be an object")
            case_id = prediction.get("case_id")
            if not isinstance(case_id, str) or not case_id.strip():
                raise CzechLegalAIBenchmarkError("prediction requires case_id")
            if case_id in prediction_map:
                raise CzechLegalAIBenchmarkError(f"duplicate prediction for {case_id}")
            prediction_map[case_id] = dict(prediction)
        gold_ids = {case["case_id"] for case in gold}
        unexpected = sorted(set(prediction_map) - gold_ids)
        if unexpected:
            raise CzechLegalAIBenchmarkError(
                f"predictions contain unknown case IDs: {unexpected}"
            )

        task_stats: dict[str, dict[str, int]] = defaultdict(
            lambda: {"cases": 0, "correct": 0, "answered": 0, "abstained": 0}
        )
        results: list[dict[str, Any]] = []
        missing_predictions = 0
        total_correct = 0
        for case in gold:
            case_id = case["case_id"]
            task = case["task_type"]
            prediction = prediction_map.get(case_id)
            if prediction is None:
                missing_predictions += 1
                task_stats[task]["cases"] += 1
                results.append({
                    "case_id": case_id,
                    "task_type": task,
                    "status": "missing_prediction",
                    "correct": False,
                })
                continue
            correct = False
            details: dict[str, Any] = {}
            abstained = prediction.get("abstained") is True
            if abstained:
                task_stats[task]["abstained"] += 1
            else:
                task_stats[task]["answered"] += 1

            if task == "provision_retrieval":
                expected = self._string_set(
                    case["expected_provision_ids"], "expected_provision_ids"
                )
                actual = self._string_set(
                    prediction.get("provision_ids", []), "provision_ids"
                )
                true_positive = len(expected & actual)
                precision = self._ratio(true_positive, len(actual))
                recall = self._ratio(true_positive, len(expected))
                f1 = (
                    round(2 * precision * recall / (precision + recall), 4)
                    if precision is not None and recall is not None and precision + recall
                    else 0.0
                )
                correct = actual == expected and not abstained
                details = {
                    "precision": precision, "recall": recall, "f1": f1,
                    "expected_count": len(expected), "predicted_count": len(actual),
                }
            elif task == "citation_resolution":
                actual = prediction.get("citation")
                correct = (
                    isinstance(actual, str)
                    and self._normalize_citation(actual)
                    == self._normalize_citation(case["expected_citation"])
                    and not abstained
                )
                details = {
                    "expected_citation": case["expected_citation"],
                    "actual_citation": actual,
                }
            elif task == "temporal_version":
                actual = prediction.get("version_id")
                actual_date = prediction.get("as_of_date")
                expected_date = case.get("as_of_date")
                correct = (
                    actual == case["expected_version_id"]
                    and actual_date == expected_date
                    and not abstained
                )
                details = {
                    "expected_version_id": case["expected_version_id"],
                    "actual_version_id": actual,
                    "expected_as_of_date": expected_date,
                    "actual_as_of_date": actual_date,
                }
            elif task == "amendment_relation":
                expected = self._string_set(case["expected_relation_ids"], "expected_relation_ids")
                actual = self._string_set(
                    prediction.get("relation_ids", []), "relation_ids"
                )
                correct = actual == expected and not abstained
                details = {
                    "missing_relation_ids": sorted(expected - actual),
                    "unexpected_relation_ids": sorted(actual - expected),
                }
            elif task == "evidence_grounding":
                expected = self._string_set(case["required_evidence_ids"], "required_evidence_ids")
                actual = self._string_set(
                    prediction.get("evidence_ids", []), "evidence_ids"
                )
                correct = expected.issubset(actual) and not abstained
                details = {
                    "missing_evidence_ids": sorted(expected - actual),
                    "extra_evidence_ids": sorted(actual - expected),
                }
            else:
                correct = abstained is case["expected_abstain"]
                details = {
                    "expected_abstain": case["expected_abstain"],
                    "actual_abstain": abstained,
                }

            task_stats[task]["cases"] += 1
            if correct:
                task_stats[task]["correct"] += 1
                total_correct += 1
            results.append({
                "case_id": case_id,
                "task_type": task,
                "status": "correct" if correct else "incorrect",
                "correct": correct,
                "abstained": abstained,
                "details": details,
            })

        by_task: dict[str, dict[str, Any]] = {}
        for task, stats in sorted(task_stats.items()):
            by_task[task] = {
                **stats,
                "accuracy": self._ratio(stats["correct"], stats["cases"]),
                "answer_rate": self._ratio(stats["answered"], stats["cases"]),
                "abstention_rate": self._ratio(stats["abstained"], stats["cases"]),
            }
        total_cases = len(gold)
        report = {
            "schema_id": self.SCHEMA_ID,
            "schema_version": self.SCHEMA_VERSION,
            "run_id": run_id or self._canonical_hash({
                "system_id": system_id, "system_version": system_version,
                "case_ids": sorted(gold_ids),
                "prediction_ids": sorted(prediction_map),
            }),
            "system_id": system_id,
            "system_version": system_version,
            "benchmark_case_count": total_cases,
            "prediction_count": len(prediction_map),
            "missing_prediction_count": missing_predictions,
            "unexpected_prediction_count": 0,
            "correct_count": total_correct,
            "overall_accuracy": self._ratio(total_correct, total_cases),
            "by_task": by_task,
            "results": results,
            "benchmark_definition_hash": self._canonical_hash(gold),
            "predictions_hash": self._canonical_hash(
                [prediction_map[key] for key in sorted(prediction_map)]
            ),
            "legal_correctness_certified": False,
            "production_readiness_certified": False,
        }
        report["report_hash"] = self._canonical_hash(report)
        return report

    @staticmethod
    def _normalize_citation(value: str) -> str:
        return re.sub(r"\\s+", "", value).casefold()

    @staticmethod
    def validate_report(report: dict[str, Any]) -> bool:
        if not isinstance(report, dict):
            return False
        expected_hash = report.get("report_hash")
        if not isinstance(expected_hash, str) or not _SHA256.fullmatch(expected_hash):
            return False
        payload = dict(report)
        payload.pop("report_hash", None)
        return CzechLegalAIBenchmark._canonical_hash(payload) == expected_hash
