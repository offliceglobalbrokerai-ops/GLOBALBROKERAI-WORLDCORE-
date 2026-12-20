"""Regression comparison and fail-closed release gate for Czech legal AI.

Consumes hash-verified benchmark reports and explicit local test evidence. It
does not run tests, validate legal gold labels, or certify legal correctness.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any, Iterable

from .czech_legal_ai_benchmark import CzechLegalAIBenchmark

_ALLOWED_CHECK_STATUSES = {"passed", "failed", "not_run"}


class CzechLegalAIRegressionReleaseGateError(ValueError):
    """Invalid baseline, candidate report, policy, or release evidence."""


class CzechLegalAIRegressionReleaseGate:
    """Compare benchmark runs and produce an auditable release decision."""

    SCHEMA_ID = "GLOBALBROKERAI-CZ-LEGAL-AI-REGRESSION-RELEASE-GATE"
    SCHEMA_VERSION = "1.0.0"

    @staticmethod
    def _hash(value: Any) -> str:
        encoded = json.dumps(
            value, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode("utf-8")
        return hashlib.sha256(encoded).hexdigest()

    @staticmethod
    def _validate_thresholds(
        minimum_task_accuracy: dict[str, float],
        maximum_overall_drop: float,
    ) -> dict[str, float]:
        if not isinstance(minimum_task_accuracy, dict):
            raise CzechLegalAIRegressionReleaseGateError(
                "minimum_task_accuracy must be an object"
            )
        normalized: dict[str, float] = {}
        for task, value in minimum_task_accuracy.items():
            if not isinstance(task, str) or not task.strip():
                raise CzechLegalAIRegressionReleaseGateError("task threshold key is invalid")
            if type(value) not in (int, float) or not 0 <= value <= 1:
                raise CzechLegalAIRegressionReleaseGateError(
                    f"threshold for {task} must be between 0 and 1"
                )
            normalized[task] = float(value)
        if (
            type(maximum_overall_drop) not in (int, float)
            or not 0 <= maximum_overall_drop <= 1
        ):
            raise CzechLegalAIRegressionReleaseGateError(
                "maximum_overall_drop must be between 0 and 1"
            )
        return normalized

    @staticmethod
    def _validate_checks(checks: Iterable[dict[str, Any]]) -> list[dict[str, str]]:
        normalized: list[dict[str, str]] = []
        seen: set[str] = set()
        for index, check in enumerate(checks):
            if not isinstance(check, dict):
                raise CzechLegalAIRegressionReleaseGateError(
                    f"release check {index} must be an object"
                )
            check_id = check.get("check_id")
            status = check.get("status")
            if not isinstance(check_id, str) or not check_id.strip():
                raise CzechLegalAIRegressionReleaseGateError(
                    f"release check {index} requires check_id"
                )
            if check_id in seen:
                raise CzechLegalAIRegressionReleaseGateError(
                    f"duplicate release check: {check_id}"
                )
            if status not in _ALLOWED_CHECK_STATUSES:
                raise CzechLegalAIRegressionReleaseGateError(
                    f"release check {check_id} has invalid status"
                )
            evidence_ref = check.get("evidence_ref", "")
            if not isinstance(evidence_ref, str):
                raise CzechLegalAIRegressionReleaseGateError(
                    f"release check {check_id} evidence_ref must be text"
                )
            seen.add(check_id)
            normalized.append({
                "check_id": check_id,
                "status": status,
                "evidence_ref": evidence_ref,
            })
        return normalized

    def evaluate(
        self,
        baseline_report: dict[str, Any],
        candidate_report: dict[str, Any],
        *,
        release_checks: Iterable[dict[str, Any]],
        required_check_ids: Iterable[str],
        minimum_task_accuracy: dict[str, float] | None = None,
        maximum_overall_drop: float = 0.02,
        require_same_benchmark: bool = True,
    ) -> dict[str, Any]:
        if not CzechLegalAIBenchmark.validate_report(baseline_report):
            raise CzechLegalAIRegressionReleaseGateError(
                "baseline benchmark report hash is invalid"
            )
        if not CzechLegalAIBenchmark.validate_report(candidate_report):
            raise CzechLegalAIRegressionReleaseGateError(
                "candidate benchmark report hash is invalid"
            )
        for label, report in (
            ("baseline", baseline_report),
            ("candidate", candidate_report),
        ):
            score = report.get("overall_accuracy")
            if type(score) not in (int, float) or not 0 <= score <= 1:
                raise CzechLegalAIRegressionReleaseGateError(
                    f"{label} overall_accuracy must be between 0 and 1"
                )
            task_scores = report.get("by_task")
            if not isinstance(task_scores, dict):
                raise CzechLegalAIRegressionReleaseGateError(
                    f"{label} by_task must be an object"
                )
            for task_name, task_result in task_scores.items():
                if not isinstance(task_result, dict):
                    raise CzechLegalAIRegressionReleaseGateError(
                        f"{label} task {task_name} must be an object"
                    )
                task_score = task_result.get("accuracy")
                if task_score is not None and (
                    type(task_score) not in (int, float)
                    or not 0 <= task_score <= 1
                ):
                    raise CzechLegalAIRegressionReleaseGateError(
                        f"{label} task {task_name} accuracy is invalid"
                    )
        if not isinstance(require_same_benchmark, bool):
            raise CzechLegalAIRegressionReleaseGateError(
                "require_same_benchmark must be boolean"
            )
        thresholds = self._validate_thresholds(
            minimum_task_accuracy or {}, maximum_overall_drop
        )
        checks = self._validate_checks(release_checks)
        if isinstance(required_check_ids, (str, bytes)):
            raise CzechLegalAIRegressionReleaseGateError(
                "required_check_ids must be an iterable of IDs, not text"
            )
        required_values = list(required_check_ids)
        if any(not isinstance(item, str) or not item.strip() for item in required_values):
            raise CzechLegalAIRegressionReleaseGateError(
                "required_check_ids must contain non-empty strings"
            )
        required = set(required_values)
        check_map = {item["check_id"]: item for item in checks}
        failures: list[dict[str, Any]] = []

        if require_same_benchmark and (
            baseline_report.get("benchmark_definition_hash")
            != candidate_report.get("benchmark_definition_hash")
        ):
            failures.append({
                "code": "BENCHMARK_DEFINITION_CHANGED",
                "severity": "blocker",
            })

        baseline_accuracy = baseline_report.get("overall_accuracy")
        candidate_accuracy = candidate_report.get("overall_accuracy")
        if (
            type(baseline_accuracy) not in (int, float)
            or type(candidate_accuracy) not in (int, float)
        ):
            failures.append({
                "code": "OVERALL_ACCURACY_UNAVAILABLE",
                "severity": "blocker",
            })
            overall_drop = None
        else:
            overall_drop = round(float(baseline_accuracy - candidate_accuracy), 4)
            if overall_drop > maximum_overall_drop:
                failures.append({
                    "code": "OVERALL_ACCURACY_REGRESSION",
                    "severity": "blocker",
                    "baseline": baseline_accuracy,
                    "candidate": candidate_accuracy,
                    "drop": overall_drop,
                    "maximum_allowed_drop": maximum_overall_drop,
                })

        task_comparisons: dict[str, dict[str, Any]] = {}
        baseline_tasks = baseline_report.get("by_task", {})
        candidate_tasks = candidate_report.get("by_task", {})
        if not isinstance(baseline_tasks, dict) or not isinstance(candidate_tasks, dict):
            raise CzechLegalAIRegressionReleaseGateError(
                "benchmark by_task values must be objects"
            )
        for task, threshold in sorted(thresholds.items()):
            baseline_task = baseline_tasks.get(task, {})
            candidate_task = candidate_tasks.get(task, {})
            score = candidate_task.get("accuracy") if isinstance(candidate_task, dict) else None
            previous = baseline_task.get("accuracy") if isinstance(baseline_task, dict) else None
            task_comparisons[task] = {
                "baseline_accuracy": previous,
                "candidate_accuracy": score,
                "minimum_required_accuracy": threshold,
            }
            if type(score) not in (int, float) or score < threshold:
                failures.append({
                    "code": "TASK_ACCURACY_BELOW_THRESHOLD",
                    "severity": "blocker",
                    "task_type": task,
                    "candidate_accuracy": score,
                    "minimum_required_accuracy": threshold,
                })

        missing_checks = sorted(required - set(check_map))
        for check_id in missing_checks:
            failures.append({
                "code": "REQUIRED_CHECK_MISSING",
                "severity": "blocker",
                "check_id": check_id,
            })
        for check_id in sorted(required & set(check_map)):
            check = check_map[check_id]
            if check["status"] != "passed":
                failures.append({
                    "code": "REQUIRED_CHECK_NOT_PASSED",
                    "severity": "blocker",
                    "check_id": check_id,
                    "status": check["status"],
                })
            if not check["evidence_ref"].strip():
                failures.append({
                    "code": "REQUIRED_CHECK_EVIDENCE_MISSING",
                    "severity": "blocker",
                    "check_id": check_id,
                })

        decision = "approved_for_release_candidate" if not failures else "blocked"
        payload = {
            "schema_id": self.SCHEMA_ID,
            "schema_version": self.SCHEMA_VERSION,
            "decision": decision,
            "baseline_run_id": baseline_report.get("run_id"),
            "candidate_run_id": candidate_report.get("run_id"),
            "baseline_system_version": baseline_report.get("system_version"),
            "candidate_system_version": candidate_report.get("system_version"),
            "benchmark_definition_hash": candidate_report.get(
                "benchmark_definition_hash"
            ),
            "baseline_accuracy": baseline_accuracy,
            "candidate_accuracy": candidate_accuracy,
            "overall_accuracy_drop": overall_drop,
            "maximum_overall_drop": maximum_overall_drop,
            "task_comparisons": task_comparisons,
            "release_checks": checks,
            "required_check_ids": sorted(required),
            "missing_check_ids": missing_checks,
            "failures": failures,
            "release_gate_passed": not failures,
            "legal_correctness_certified": False,
            "production_readiness_certified": False,
            "deployment_executed": False,
        }
        payload["decision_id"] = self._hash(payload)
        return payload

    @staticmethod
    def verify_decision(decision: dict[str, Any]) -> bool:
        if not isinstance(decision, dict):
            return False
        decision_id = decision.get("decision_id")
        if not isinstance(decision_id, str) or len(decision_id) != 64:
            return False
        payload = dict(decision)
        payload.pop("decision_id", None)
        return CzechLegalAIRegressionReleaseGate._hash(payload) == decision_id
