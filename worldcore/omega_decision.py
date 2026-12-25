"""Evidence-backed, deterministic decision evaluation for OMEGA.

This module ranks explicit alternatives using transparent criteria. It never
executes a recommendation or substitutes for an authorized human decision.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from math import isfinite
from typing import Any
from uuid import uuid4


@dataclass(frozen=True)
class DecisionOption:
    option_id: str
    title: str
    impact: int
    confidence: float
    reversibility: int
    risk: int
    cost: float
    evidence_refs: tuple[str, ...] = ()
    external_effect: bool = False


class OmegaDecisionEngine:
    """Scores alternatives with fixed, disclosed weights and explicit safety gates."""

    version = "1.0.0"
    MAX_OPTIONS = 10

    def evaluate(
        self,
        subject: str,
        options: list[dict[str, Any]],
        *,
        budget: float | None = None,
        actor: str = "omega",
    ) -> dict[str, Any]:
        if not isinstance(subject, str) or not subject.strip() or len(subject) > 300:
            raise ValueError("subject must contain 1 to 300 characters")
        if not isinstance(actor, str) or not actor.strip() or len(actor) > 128:
            raise ValueError("actor must contain 1 to 128 characters")
        if not isinstance(options, list) or not 2 <= len(options) <= self.MAX_OPTIONS:
            raise ValueError("options must contain between 2 and 10 alternatives")
        if budget is not None and (isinstance(budget, bool) or not isinstance(budget, (int, float))
                                   or not isfinite(budget) or budget < 0):
            raise ValueError("budget must be a finite non-negative number")

        parsed: list[DecisionOption] = []
        seen: set[str] = set()
        for raw in options:
            if not isinstance(raw, dict):
                raise ValueError("each option must be an object")
            option_id = raw.get("option_id")
            title = raw.get("title")
            if not isinstance(option_id, str) or not option_id.strip() or len(option_id) > 80:
                raise ValueError("each option requires an option_id of 1 to 80 characters")
            if option_id in seen:
                raise ValueError("option_id values must be unique")
            seen.add(option_id)
            if not isinstance(title, str) or not title.strip() or len(title) > 200:
                raise ValueError("each option requires a title of 1 to 200 characters")
            impact = self._integer(raw, "impact", 1, 5)
            reversibility = self._integer(raw, "reversibility", 1, 5)
            risk = self._integer(raw, "risk", 1, 5)
            confidence = raw.get("confidence")
            cost = raw.get("cost", 0)
            if isinstance(confidence, bool) or not isinstance(confidence, (int, float)) or not isfinite(confidence) or not 0 <= confidence <= 1:
                raise ValueError("confidence must be between 0 and 1")
            if isinstance(cost, bool) or not isinstance(cost, (int, float)) or not isfinite(cost) or cost < 0:
                raise ValueError("cost must be a finite non-negative number")
            evidence = raw.get("evidence_refs", [])
            if not isinstance(evidence, list) or len(evidence) > 30 or any(
                not isinstance(item, str) or not item.strip() or len(item) > 300 for item in evidence
            ):
                raise ValueError("evidence_refs must be a list of up to 30 non-empty references")
            external_effect = raw.get("external_effect", False)
            if not isinstance(external_effect, bool):
                raise ValueError("external_effect must be boolean")
            parsed.append(DecisionOption(
                option_id.strip(), title.strip(), impact, float(confidence),
                reversibility, risk, float(cost), tuple(item.strip() for item in evidence),
                external_effect,
            ))

        max_cost = max((item.cost for item in parsed), default=0.0)
        scored = []
        for option in parsed:
            cost_score = 5.0 if max_cost == 0 else 5.0 * (1.0 - option.cost / max_cost)
            budget_fit = budget is None or option.cost <= budget
            score = (
                option.impact * 20.0
                + option.confidence * 25.0
                + option.reversibility * 10.0
                + cost_score * 5.0
                - option.risk * 10.0
            )
            if not budget_fit:
                score -= 30.0
            scored.append({
                **asdict(option),
                "evidence_refs": list(option.evidence_refs),
                "budget_fit": budget_fit,
                "score": round(score, 2),
                "score_breakdown": {
                    "impact": round(option.impact * 20.0, 2),
                    "confidence": round(option.confidence * 25.0, 2),
                    "reversibility": round(option.reversibility * 10.0, 2),
                    "cost_efficiency": round(cost_score * 5.0, 2),
                    "risk_penalty": round(option.risk * 10.0, 2),
                    "budget_penalty": 0.0 if budget_fit else 30.0,
                },
            })

        ranked = sorted(scored, key=lambda item: (-item["score"], item["option_id"]))
        best = ranked[0]
        tied = len(ranked) > 1 and ranked[0]["score"] == ranked[1]["score"]
        has_evidence = bool(best["evidence_refs"])
        high_risk = best["risk"] >= 4 or best["reversibility"] <= 2 or best["external_effect"]
        all_over_budget = not any(item["budget_fit"] for item in ranked)
        if tied or not has_evidence or all_over_budget:
            status = "needs_human_review"
            recommended = None
        else:
            status = "recommendation_ready"
            recommended = best["option_id"]

        return {
            "decision_id": str(uuid4()),
            "subject": subject.strip(),
            "status": status,
            "recommended_option_id": recommended,
            "approval_required": high_risk or status != "recommendation_ready",
            "execution_authorized": False,
            "human_decision_required": True,
            "reason_codes": [
                code for condition, code in (
                    (tied, "score_tie"),
                    (not has_evidence, "top_option_missing_evidence"),
                    (all_over_budget, "all_options_over_budget"),
                    (high_risk, "high_risk_or_low_reversibility"),
                ) if condition
            ],
            "scoring": {
                "formula": "impact*20 + confidence*25 + reversibility*10 + cost_efficiency*5 - risk*10 - budget_penalty",
                "weights": {"impact": 20, "confidence": 25, "reversibility": 10, "cost_efficiency": 5, "risk": -10},
                "budget_penalty": 30,
                "tie_policy": "human_review_no_automatic_winner",
            },
            "ranked_options": ranked,
            "actor": actor.strip(),
        }


    def prioritize_tasks(self, tasks: list[dict[str, Any]]) -> dict[str, Any]:
        """Rank operational tasks; blocked work can never be selected as next."""
        if not isinstance(tasks, list) or not 1 <= len(tasks) <= 100:
            raise ValueError("tasks must contain between 1 and 100 items")
        ranked = []
        seen: set[str] = set()
        allowed_states = {"ready", "queued", "in_progress", "blocked", "awaiting_approval"}
        for task in tasks:
            if not isinstance(task, dict):
                raise ValueError("each task must be an object")
            task_id, title, state = task.get("task_id"), task.get("title"), task.get("state", "ready")
            if not isinstance(task_id, str) or not task_id.strip() or len(task_id) > 100:
                raise ValueError("each task requires a task_id of 1 to 100 characters")
            if task_id in seen:
                raise ValueError("task_id values must be unique")
            seen.add(task_id)
            if not isinstance(title, str) or not title.strip() or len(title) > 200:
                raise ValueError("each task requires a title of 1 to 200 characters")
            if state not in allowed_states:
                raise ValueError("unsupported task state")
            impact = self._integer(task, "impact", 1, 5)
            urgency = self._integer(task, "urgency", 1, 5)
            risk = self._integer(task, "risk", 1, 5)
            dependency_count = task.get("dependency_count", 0)
            if isinstance(dependency_count, bool) or not isinstance(dependency_count, int) or not 0 <= dependency_count <= 100:
                raise ValueError("dependency_count must be an integer between 0 and 100")
            blocking_others = task.get("blocking_others", False)
            if not isinstance(blocking_others, bool):
                raise ValueError("blocking_others must be boolean")
            actionable = state in {"ready", "queued"}
            score = impact * 20 + urgency * 25 + risk * 15 + (20 if blocking_others else 0) - dependency_count * 5
            ranked.append({
                "task_id": task_id, "title": title.strip(), "state": state,
                "impact": impact, "urgency": urgency, "risk": risk,
                "dependency_count": dependency_count, "blocking_others": blocking_others,
                "actionable": actionable, "score": score,
                "score_breakdown": {
                    "impact": impact * 20, "urgency": urgency * 25,
                    "risk": risk * 15, "blocking_bonus": 20 if blocking_others else 0,
                    "dependency_penalty": dependency_count * 5,
                },
            })
        ranked.sort(key=lambda item: (not item["actionable"], -item["score"], item["task_id"]))
        next_task = next((item["task_id"] for item in ranked if item["actionable"]), None)
        return {
            "prioritization_id": str(uuid4()),
            "status": "priority_order_ready" if next_task else "no_actionable_tasks",
            "recommended_next_task_id": next_task,
            "execution_authorized": False,
            "human_review_required": True,
            "formula": "impact*20 + urgency*25 + risk*15 + blocking_bonus*20 - dependency_count*5",
            "ranked_tasks": ranked,
        }

    @staticmethod
    def _integer(raw: dict[str, Any], key: str, minimum: int, maximum: int) -> int:
        value = raw.get(key)
        if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
            raise ValueError(f"{key} must be an integer between {minimum} and {maximum}")
        return value
