"""Deterministic evidence analyzer for completed evolution experiments.

This component summarizes ledger evidence and drafts bounded follow-up hypotheses.
It does not train a model, infer causality, alter acceptance gates, or approve code.
"""
from __future__ import annotations

from dataclasses import dataclass

from worldcore.ai.evolution_ledger import EvolutionLedger


@dataclass(frozen=True)
class MetricComparison:
    name: str
    baseline: float
    candidate: float
    replication: float
    change_pct: float | None
    direction: str


@dataclass(frozen=True)
class EvolutionInsight:
    code: str
    severity: str
    message: str
    metric: str | None = None


@dataclass(frozen=True)
class FollowUpHypothesis:
    statement: str
    target_metric: str
    direction: str
    rationale: str
    requires_human_review: bool = True


@dataclass(frozen=True)
class EvolutionAnalysis:
    experiment_id: str
    owner_id: str
    status: str
    comparisons: tuple[MetricComparison, ...]
    insights: tuple[EvolutionInsight, ...]
    follow_up_hypotheses: tuple[FollowUpHypothesis, ...]
    evidence_complete: bool


class EvolutionIntelligenceAnalyzer:
    """Create reproducible scorecards and cautious follow-up hypotheses."""

    def __init__(self, ledger: EvolutionLedger) -> None:
        if not isinstance(ledger, EvolutionLedger):
            raise TypeError("ledger must be an EvolutionLedger instance")
        self.ledger = ledger

    @staticmethod
    def _pct(baseline: float, candidate: float) -> float | None:
        if baseline == 0:
            return 0.0 if candidate == 0 else None
        return (candidate - baseline) / abs(baseline) * 100.0

    def analyze(self, experiment_id: str, *, owner_id: str) -> EvolutionAnalysis:
        experiment = self.ledger.get_experiment(experiment_id, owner_id=owner_id)
        if experiment is None:
            raise KeyError("experiment not found")
        measurements = self.ledger.list_measurements(
            experiment_id, owner_id=owner_id
        )
        by_role = {item.role: item for item in measurements}
        required = {"baseline", "candidate", "replication"}
        missing = sorted(required - by_role.keys())
        insights: list[EvolutionInsight] = []
        comparisons: list[MetricComparison] = []
        hypotheses: list[FollowUpHypothesis] = []
        if missing:
            insights.append(EvolutionInsight(
                "evidence_incomplete", "warning",
                "Missing measurement roles: " + ", ".join(missing),
            ))
            return EvolutionAnalysis(
                experiment_id, experiment.owner_id, experiment.status,
                (), tuple(insights), (), False,
            )

        baseline = by_role["baseline"]
        candidate = by_role["candidate"]
        replication = by_role["replication"]
        shared = sorted(
            set(baseline.metrics) & set(candidate.metrics) & set(replication.metrics)
        )
        if experiment.target_metric not in shared:
            insights.append(EvolutionInsight(
                "target_metric_missing", "error",
                "The target metric is not present in all three measurements.",
                experiment.target_metric,
            ))
        for name in shared:
            base = baseline.metrics[name]
            cand = candidate.metrics[name]
            replicated = replication.metrics[name]
            delta = self._pct(base, cand)
            direction = (
                "higher_is_better" if name == experiment.target_metric
                and experiment.direction == "higher"
                else "lower_is_better" if name == experiment.target_metric
                else "unclassified"
            )
            comparisons.append(MetricComparison(
                name, base, cand, replicated, delta, direction
            ))
            if delta is None:
                insights.append(EvolutionInsight(
                    "zero_baseline_nonzero_candidate", "info",
                    "Percentage change is undefined because the baseline is zero.",
                    name,
                ))
            if cand != replicated:
                tolerance = max(abs(cand) * 0.05, 1e-9)
                if abs(replicated - cand) > tolerance:
                    insights.append(EvolutionInsight(
                        "replication_divergence", "warning",
                        "Independent replication differs from the candidate by more than 5%.",
                        name,
                    ))


        for measurement in measurements:
            if not measurement.correctness_passed:
                insights.append(EvolutionInsight(
                    f"{measurement.role}_correctness_failed", "error",
                    f"{measurement.role} correctness gate failed.",
                ))
            if not measurement.security_passed:
                insights.append(EvolutionInsight(
                    f"{measurement.role}_security_failed", "error",
                    f"{measurement.role} security gate failed.",
                ))
        if any(item.environment != baseline.environment for item in measurements):
            insights.append(EvolutionInsight(
                "environment_mismatch", "error",
                "Measurements were collected in different environments.",
            ))
        if candidate.commit_ref != experiment.candidate_ref:
            insights.append(EvolutionInsight(
                "candidate_commit_mismatch", "error",
                "Candidate measurement commit does not match the experiment.",
            ))
        if baseline.commit_ref != experiment.baseline_commit:
            insights.append(EvolutionInsight(
                "baseline_commit_mismatch", "error",
                "Baseline measurement commit does not match the experiment.",
            ))
        if replication.commit_ref != experiment.candidate_ref:
            insights.append(EvolutionInsight(
                "replication_commit_mismatch", "error",
                "Replication commit does not match the candidate.",
            ))

        target = next(
            (item for item in comparisons if item.name == experiment.target_metric),
            None,
        )
        has_gate_errors = any(item.severity == "error" for item in insights)
        follow_up_allowed = (
            experiment.status == "verified_for_human_review" and not has_gate_errors
        )
        if target is not None and target.change_pct is not None and follow_up_allowed:
            improves = (
                target.change_pct >= experiment.minimum_improvement_pct
                if experiment.direction == "higher"
                else target.change_pct <= -experiment.minimum_improvement_pct
            )
            if not improves:
                insights.append(EvolutionInsight(
                    "target_improvement_not_met", "warning",
                    "The target metric did not meet the configured improvement threshold.",
                    experiment.target_metric,
                ))
            else:
                hypotheses.append(FollowUpHypothesis(
                    statement=(
                        f"Test whether the measured {experiment.target_metric} gain "
                        "persists under a second independently defined workload."
                    ),
                    target_metric=experiment.target_metric,
                    direction=experiment.direction,
                    rationale=(
                        "The recorded target metric improved; a new workload is needed "
                        "to test generalization rather than assume it."
                    ),
                ))
        elif (
            target is not None and target.baseline == 0 and target.candidate > 0
            and follow_up_allowed
        ):
            hypotheses.append(FollowUpHypothesis(
                statement="Verify the nonzero result with a workload whose baseline is nonzero.",
                target_metric=experiment.target_metric,
                direction=experiment.direction,
                rationale="Percentage improvement cannot be estimated from a zero baseline.",
            ))



        return EvolutionAnalysis(
            experiment_id=experiment.experiment_id,
            owner_id=experiment.owner_id,
            status=experiment.status,
            comparisons=tuple(comparisons),
            insights=tuple(insights),
            follow_up_hypotheses=tuple(hypotheses),
            evidence_complete=True,
        )
