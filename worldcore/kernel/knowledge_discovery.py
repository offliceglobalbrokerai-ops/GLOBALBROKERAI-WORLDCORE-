"""Bounded knowledge-discovery registry for hypotheses and test plans.

The registry structures research work and records review decisions. It does not
crawl the internet, establish novelty, or execute proposed tests or code.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from typing import Any


_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")


class DiscoveryError(ValueError):
    """Invalid research record or exceeded discovery limits."""


def _canonical(value: object) -> str:
    try:
        return json.dumps(value, sort_keys=True, separators=(",", ":"),
                          ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise DiscoveryError("research records must contain finite JSON data") from exc


@dataclass(frozen=True)
class ResearchQuestion:
    question_id: str
    question: str
    scope: str


@dataclass(frozen=True)
class Hypothesis:
    hypothesis_id: str
    question_id: str
    statement: str
    rationale: str
    provenance: tuple[str, ...]


@dataclass(frozen=True)
class TestPlan:
    plan_id: str
    hypothesis_id: str
    objective: str
    cases: tuple[dict[str, Any], ...]


class KnowledgeDiscoveryRegistry:
    """Store bounded hypotheses, test plans, and append-only review evidence."""

    def __init__(self, *, max_questions: int = 128, max_hypotheses: int = 512,
                 max_plans: int = 512, max_cases_per_plan: int = 128) -> None:
        for name, value in (
            ("max_questions", max_questions), ("max_hypotheses", max_hypotheses),
            ("max_plans", max_plans), ("max_cases_per_plan", max_cases_per_plan),
        ):
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                raise ValueError(f"{name} must be a positive integer")
        self._limits = (max_questions, max_hypotheses, max_plans, max_cases_per_plan)
        self._questions: dict[str, ResearchQuestion] = {}
        self._hypotheses: dict[str, Hypothesis] = {}
        self._plans: dict[str, TestPlan] = {}
        self._decisions: dict[str, str] = {}
        self._events: list[dict[str, Any]] = []

    def _record(self, event_type: str, payload: dict[str, Any]) -> None:
        previous = self._events[-1]["event_sha256"] if self._events else "0" * 64
        body = {"sequence": len(self._events) + 1, "type": event_type,
                "payload": payload, "previous_sha256": previous}
        body["event_sha256"] = hashlib.sha256(_canonical(body).encode("utf-8")).hexdigest()
        self._events.append(body)

    def add_question(self, question: ResearchQuestion) -> None:
        if not isinstance(question, ResearchQuestion):
            raise DiscoveryError("question must be a ResearchQuestion")
        if not _ID.fullmatch(question.question_id) or not question.question.strip() or not question.scope.strip():
            raise DiscoveryError("question ID, question, and scope must be non-empty and canonical")
        if question.question_id in self._questions:
            raise DiscoveryError("duplicate question ID")
        if len(self._questions) >= self._limits[0]:
            raise DiscoveryError("question limit exceeded")
        self._questions[question.question_id] = question
        self._record("question_added", {"question_id": question.question_id,
                                        "question": question.question, "scope": question.scope})

    def add_hypothesis(self, hypothesis: Hypothesis) -> None:
        if not isinstance(hypothesis, Hypothesis):
            raise DiscoveryError("hypothesis must be a Hypothesis")
        if not _ID.fullmatch(hypothesis.hypothesis_id) or hypothesis.question_id not in self._questions:
            raise DiscoveryError("hypothesis ID or parent question is invalid")
        if hypothesis.hypothesis_id in self._hypotheses:
            raise DiscoveryError("duplicate hypothesis ID")
        if len(self._hypotheses) >= self._limits[1]:
            raise DiscoveryError("hypothesis limit exceeded")
        if not hypothesis.statement.strip() or not hypothesis.rationale.strip():
            raise DiscoveryError("hypothesis statement and rationale are required")
        if not hypothesis.provenance or any(not isinstance(item, str) or not item.strip()
                                             for item in hypothesis.provenance):
            raise DiscoveryError("at least one non-empty provenance reference is required")
        self._hypotheses[hypothesis.hypothesis_id] = hypothesis
        self._decisions[hypothesis.hypothesis_id] = "pending"
        self._record("hypothesis_proposed", {
            "hypothesis_id": hypothesis.hypothesis_id, "question_id": hypothesis.question_id,
            "statement": hypothesis.statement, "rationale": hypothesis.rationale,
            "provenance": list(hypothesis.provenance),
        })

    def add_test_plan(self, plan: TestPlan) -> None:
        if not isinstance(plan, TestPlan):
            raise DiscoveryError("plan must be a TestPlan")
        if not _ID.fullmatch(plan.plan_id) or plan.hypothesis_id not in self._hypotheses:
            raise DiscoveryError("test plan ID or hypothesis reference is invalid")
        if self._decisions[plan.hypothesis_id] != "approved":
            raise DiscoveryError("test plan requires an approved hypothesis")
        if plan.plan_id in self._plans:
            raise DiscoveryError("duplicate test plan ID")
        if len(self._plans) >= self._limits[2]:
            raise DiscoveryError("test plan limit exceeded")
        if not plan.objective.strip() or not plan.cases or len(plan.cases) > self._limits[3]:
            raise DiscoveryError("test objective and bounded non-empty cases are required")
        safe_cases: list[dict[str, Any]] = []
        for case in plan.cases:
            if not isinstance(case, dict):
                raise DiscoveryError("each test case must be a JSON object")
            _canonical(case)
            safe_cases.append(json.loads(_canonical(case)))
        self._plans[plan.plan_id] = TestPlan(
            plan.plan_id, plan.hypothesis_id, plan.objective, tuple(safe_cases)
        )
        self._record("test_plan_proposed", {
            "plan_id": plan.plan_id, "hypothesis_id": plan.hypothesis_id,
            "objective": plan.objective, "cases": safe_cases,
        })

    def review_hypothesis(self, hypothesis_id: str, *, decision: str, reviewer: str,
                          reason: str) -> None:
        if hypothesis_id not in self._hypotheses:
            raise DiscoveryError("unknown hypothesis")
        if self._decisions[hypothesis_id] != "pending":
            raise DiscoveryError("hypothesis already reviewed; decisions are immutable")
        if decision not in ("approved", "rejected") or not reviewer.strip() or not reason.strip():
            raise DiscoveryError("valid decision, reviewer, and reason are required")
        self._decisions[hypothesis_id] = decision
        self._record("hypothesis_reviewed", {
            "hypothesis_id": hypothesis_id, "decision": decision,
            "reviewer": reviewer, "reason": reason,
        })

    def snapshot(self) -> dict[str, Any]:
        events = [dict(event) for event in self._events]
        return {
            "schema_version": 1,
            "questions": len(self._questions),
            "hypotheses": len(self._hypotheses),
            "test_plans": len(self._plans),
            "decisions": dict(sorted(self._decisions.items())),
            "event_count": len(events),
            "events": events,
            "event_chain_sha256": events[-1]["event_sha256"] if events else "0" * 64,
            "limitations": [
                "records are in-memory and are not durable across process restarts",
                "provenance references are operator-supplied and are not independently verified",
                "review approval is a workflow decision, not proof of truth or novelty",
                "test plans are proposals and are not executed by this registry",
            ],
        }
