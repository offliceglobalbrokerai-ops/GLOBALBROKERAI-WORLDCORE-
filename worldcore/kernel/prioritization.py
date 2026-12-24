"""Deterministic, explainable prioritization for Kernel Self-Doctor findings."""
from __future__ import annotations

from collections import Counter
from typing import Any


class KernelFindingPrioritizer:
    """Assign stable priority bands without estimating unsupported probabilities.

    Scores are ordinal labels (not percentages or likelihood estimates). Unknown
    severities are escalated for operator review rather than silently downgraded.
    The input findings are never mutated.
    """

    _BANDS = {
        "critical": (
            "P0", 100, "critical",
            "Immediate operator attention; preserve evidence before changes.",
        ),
        "high": (
            "P1", 80, "high",
            "Address after P0 findings; review evidence and dependencies.",
        ),
        "medium": (
            "P2", 60, "moderate",
            "Schedule investigation and remediation according to impact.",
        ),
        "low": ("P3", 40, "low", "Track and address during planned maintenance."),
        "info": (
            "P4", 10, "informational",
            "Informational condition; no kernel fault is asserted.",
        ),
    }

    def prioritize(self, findings: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Return copied findings ordered by priority, then stable lexical keys."""
        if not isinstance(findings, list):
            raise TypeError("findings must be a list")

        ranked: list[dict[str, Any]] = []
        for original in findings:
            if not isinstance(original, dict):
                raise TypeError("each finding must be a mapping")
            item = dict(original)
            raw_severity = item.get("severity")
            severity = raw_severity.lower() if isinstance(raw_severity, str) else ""
            unknown_severity = severity not in self._BANDS
            if unknown_severity:
                severity = "high"
                item["severity"] = severity
                item["priority_reason"] = (
                    "Unknown or missing severity was conservatively escalated to high "
                    "priority for operator review."
                )
            else:
                item["severity"] = severity
                item["priority_reason"] = self._BANDS[severity][3]

            band, score, impact, _ = self._BANDS[severity]
            item["priority"] = band
            item["priority_score"] = score
            item["impact"] = impact
            item["priority_model"] = "fixed-severity-v1"
            item["priority_score_is_probability"] = False
            item["evidence_status"] = (
                "partial"
                if item.get("check") in {"health_monitor", "health_report"}
                or not isinstance(item.get("evidence"), dict)
                else "structured"
            )
            ranked.append(item)

        ranked.sort(
            key=lambda item: (
                -int(item["priority_score"]),
                str(item.get("check", "")),
                str(item.get("title", "")),
            )
        )
        for rank, item in enumerate(ranked, start=1):
            item["priority_rank"] = rank
        return ranked

    @classmethod
    def summarize(cls, findings: list[dict[str, Any]]) -> dict[str, int]:
        """Count findings by priority band, including empty bands."""
        counts = Counter(str(item.get("priority", "")) for item in findings)
        return {band: counts.get(band, 0) for band in ("P0", "P1", "P2", "P3", "P4")}
