"""OMEGA Central Brain: deterministic, bounded planning and risk classification.

The brain converts an operator objective into a reviewable plan. It does not
execute tools, mutate kernel state, access credentials, or make legal/financial
decisions. Execution remains with explicitly authorized services and agents.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import re
from typing import Any


@dataclass(frozen=True)
class BrainStep:
    step_id: str
    title: str
    owner_agent_id: str
    purpose: str
    requires_human_approval: bool = False
    depends_on: tuple[str, ...] = ()


@dataclass(frozen=True)
class BrainPlan:
    objective: str
    domain: str
    risk_level: str
    decision: str
    rationale: str
    steps: tuple[BrainStep, ...]
    approval_required: bool
    execution_authorized: bool = False

    def to_dict(self) -> dict[str, Any]:
        result = asdict(self)
        result["steps"] = [asdict(step) for step in self.steps]
        return result


class OmegaCentralBrain:
    """Deterministic planner and policy gate for OMEGA supervisory workflows."""

    version = "1.0.0"
    _MAX_OBJECTIVE_LENGTH = 4000

    _ROUTES = (
        ("security", ("security", "breach", "incident", "vulnerability", "credential"), "agent-16"),
        ("identity", ("login", "authentication", "account", "identity", "access"), "agent-12"),
        ("data", ("data", "database", "migration", "backup", "restore"), "agent-13"),
        ("api", ("api", "endpoint", "integration", "interface"), "agent-14"),
        ("quality", ("test", "testing", "failure", "bug", "error", "regression"), "agent-15"),
        ("frontend", ("panel", "frontend", "interface", "screen", "ui"), "agent-17"),
        ("operations", ("deploy", "deployment", "install", "startup", "server"), "agent-18"),
        ("performance", ("performance", "speed", "latency", "scale", "memory"), "agent-19"),
        (
            "localization",
            ("language", "translation", "localization", "country", "locale"),
            "agent-21",
        ),
        ("payments", ("payment", "billing", "subscription", "invoice"), "agent-23"),
        (
            "personal_assistant",
            ("personal assistant", "personal x", "voice assistant", "calendar"),
            "agent-27",
        ),
        ("knowledge", ("knowledge", "document", "source", "research"), "agent-28"),
        ("market_intelligence", ("market", "competitor", "market intelligence"), "agent-29"),
        ("legal_data", ("law", "legal", "jurisdiction", "regulation"), "agent-31"),
        ("privacy", ("privacy", "personal data", "consent", "retention"), "agent-32"),
        ("monitoring", ("monitor", "health", "metrics", "alert"), "agent-33"),
        ("recovery", ("recover", "recovery", "disaster"), "agent-35"),
        ("mobile", ("android", "mobile", "termux", "device"), "agent-37"),
        (
            "architecture",
            ("architecture", "design", "core", "omega", "kernel", "module"),
            "agent-11",
        ),
    )
    _HIGH_RISK = (
        "delete", "remove permanently", "wipe", "format", "drop database",
        "transfer money", "charge", "refund", "publish", "deploy to production",
        "change permissions", "grant access", "revoke access", "disable security",
        "export personal data", "send email", "send message",
    )

    def plan(self, objective: str) -> BrainPlan:
        if not isinstance(objective, str):
            raise TypeError("objective must be text")
        normalized = " ".join(objective.split())
        if not normalized:
            raise ValueError("objective must not be empty")
        if len(normalized) > self._MAX_OBJECTIVE_LENGTH:
            raise ValueError(f"objective must be at most {self._MAX_OBJECTIVE_LENGTH} characters")

        lowered = normalized.casefold()
        domain, owner = self._route(lowered)
        high_risk_terms = [term for term in self._HIGH_RISK if term in lowered]
        risk = "high" if high_risk_terms else "standard"
        approval_required = bool(high_risk_terms)
        decision = "requires_human_approval" if approval_required else "plan_ready_for_review"
        rationale = (
            "The objective contains a potentially irreversible, externally visible, "
            "financial, or access-control action."
            if approval_required
            else "The objective can be decomposed into a reviewable plan; no action is executed."
        )
        steps = (
            BrainStep("step-1", "Clarify scope and constraints", "agent-11",
                      "Identify affected components, dependencies, and acceptance criteria."),
            BrainStep("step-2", "Perform specialist analysis", owner,
                      f"Analyze the objective within the {domain} domain and provide evidence.",
                      depends_on=("step-1",)),
            BrainStep("step-3", "Independent safety and quality review", "agent-40",
                      "Check evidence, permissions, impact, and rollback requirements.",
                      requires_human_approval=approval_required, depends_on=("step-2",)),
            BrainStep("step-4", "Prepare bounded implementation proposal", "agent-15",
                      "Produce a testable proposal. Execution requires separate authorization.",
                      requires_human_approval=approval_required, depends_on=("step-3",)),
        )
        return BrainPlan(
            objective=normalized,
            domain=domain,
            risk_level=risk,
            decision=decision,
            rationale=rationale,
            steps=steps,
            approval_required=approval_required,
        )

    @classmethod
    def _route(cls, objective: str) -> tuple[str, str]:
        for domain, keywords, agent_id in cls._ROUTES:
            if any(re.search(r"(?<![a-z0-9])" + re.escape(keyword) + r"(?![a-z0-9])", objective)
                   for keyword in keywords):
                return domain, agent_id
        return "general", "agent-11"
