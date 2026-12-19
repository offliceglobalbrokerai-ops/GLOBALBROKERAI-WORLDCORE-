"""Bounded, offline repair planner for Free Core diagnostics.

The engine classifies supplied test/tool output and creates reviewable repair plans.
It never executes commands, edits files, installs packages, or applies patches.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import asdict, dataclass


class SelfRepairError(ValueError):
    """Raised when diagnostic input is invalid or exceeds safe bounds."""


@dataclass(frozen=True)
class RepairPlan:
    fingerprint: str
    category: str
    severity: str
    status: str
    summary: str
    proposed_steps: tuple[str, ...]
    requires_human_approval: bool = True
    auto_applicable: bool = False

    def to_dict(self) -> dict[str, object]:
        result = asdict(self)
        result["proposed_steps"] = list(self.proposed_steps)
        return result


_RULES: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    (
        "test_assertion",
        "medium",
        (
            r"\bFAILED\b.*::",
            r"AssertionError",
            r"assert .* failed",
        ),
    ),
    (
        "import_or_dependency",
        "high",
        (r"ModuleNotFoundError", r"ImportError", r"No module named"),
    ),
    (
        "syntax_or_parse",
        "high",
        (r"SyntaxError", r"IndentationError", r"unterminated string"),
    ),
    (
        "permission_or_policy",
        "high",
        (r"PermissionError", r"not authorized", r"access denied", r"not_in_free_core_allowlist"),
    ),
    (
        "timeout_or_resource",
        "high",
        (r"TimeoutError", r"timed out", r"out of memory", r"MemoryError"),
    ),
    (
        "network_or_external_service",
        "high",
        (r"ConnectionError", r"Connection refused", r"HTTP 5\\d\\d", r"DNS", r"network is unreachable"),
    ),
    (
        "security_or_integrity",
        "critical",
        (r"invalid signature", r"integrity verification", r"tamper", r"tenant isolation"),
    ),
)

_GUIDANCE: dict[str, tuple[str, ...]] = {
    "test_assertion": (
        "Locate the first failing assertion and its owning test.",
        "Compare expected behavior with the current policy and documented contract.",
        "Add a minimal regression test before changing implementation.",
        "Prepare a narrow patch and rerun the affected test plus the security suite.",
    ),
    "import_or_dependency": (
        "Confirm the import path and package ownership.",
        "Check the declared project dependencies and supported Python version.",
        "Prefer an existing project dependency; do not install packages automatically.",
        "Add an import or packaging regression test and rerun CI.",
    ),
    "syntax_or_parse": (
        "Inspect the reported file and exact line in the traceback.",
        "Make the smallest syntax-only correction.",
        "Run the formatter or parser and the affected test module.",
    ),
    "permission_or_policy": (
        "Identify the policy boundary and the feature entitlement involved.",
        "Do not weaken authorization to make a test pass.",
        "Correct the caller or test fixture while preserving default-deny behavior.",
        "Add a test for both allowed and denied access.",
    ),
    "timeout_or_resource": (
        "Reproduce with a bounded test and record resource limits.",
        "Inspect loops, queue leases, retries, and cleanup paths.",
        "Add explicit bounds and a regression test; do not increase limits blindly.",
    ),
    "network_or_external_service": (
        "Determine whether the external dependency is required for Free Core.",
        "Prefer a local deterministic adapter or a clear unavailable-state response.",
        "Do not add credentials, paid services, or hidden network fallbacks.",
    ),
    "security_or_integrity": (
        "Treat the issue as a release blocker until independently reviewed.",
        "Preserve fail-closed behavior and collect reproducible evidence.",
        "Require security-owner approval; never auto-apply a security-sensitive patch.",
    ),
    "unknown": (
        "Preserve the complete traceback and reproduce the issue in an isolated test.",
        "Identify the owning component and expected behavior before proposing a change.",
        "Require human review because no safe deterministic repair rule matched.",
    ),
}


class SelfRepairEngine:
    """Create deterministic, offline, non-executable repair plans from diagnostics."""

    MAX_INPUT_CHARS = 256_000
    MAX_PLANS = 100

    def analyze(self, diagnostic_text: str) -> list[RepairPlan]:
        if not isinstance(diagnostic_text, str) or not diagnostic_text.strip():
            raise SelfRepairError("diagnostic_text must be a non-empty string")
        if len(diagnostic_text) > self.MAX_INPUT_CHARS:
            raise SelfRepairError("diagnostic_text exceeds the configured size limit")

        normalized = diagnostic_text[: self.MAX_INPUT_CHARS]
        matched: list[RepairPlan] = []
        for category, severity, patterns in _RULES:
            if any(re.search(pattern, normalized, re.IGNORECASE) for pattern in patterns):
                matched.append(self._plan(category, severity, normalized))
                if len(matched) >= self.MAX_PLANS:
                    break
        if not matched:
            matched.append(self._plan("unknown", "medium", normalized))
        return matched

    @staticmethod
    def _plan(category: str, severity: str, evidence: str) -> RepairPlan:
        digest = hashlib.sha256(evidence.encode("utf-8")).hexdigest()
        status = "security_review_required" if severity == "critical" else "human_review_required"
        return RepairPlan(
            fingerprint=digest,
            category=category,
            severity=severity,
            status=status,
            summary=f"Detected diagnostic category: {category}",
            proposed_steps=_GUIDANCE[category],
        )

    def report(self, diagnostic_text: str) -> dict[str, object]:
        plans = self.analyze(diagnostic_text)
        return {
            "engine": "WORLDCORE SELF-REPAIR ENGINE X",
            "mode": "offline_diagnostic_planning",
            "plans": [plan.to_dict() for plan in plans],
            "automatic_file_changes": False,
            "command_execution": False,
            "network_access": False,
            "paid_dependencies": False,
            "human_approval_required": True,
            "limitations": [
                "The engine classifies supplied diagnostics; it does not prove root cause.",
                "Proposed steps are not verified patches and may require specialist review.",
                "It cannot guarantee detection or repair of every possible defect.",
            ],
        }
