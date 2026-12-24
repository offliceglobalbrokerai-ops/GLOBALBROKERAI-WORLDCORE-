"""Read-only kernel diagnostics with stable, actionable findings.

Self-Doctor never changes kernel state. It translates the existing health report
into findings; remediation is delegated to the separately approved repair layer.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
import hashlib
import json
from typing import Any, Mapping


_SEVERITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3, "info": 4}


@dataclass(frozen=True)
class KernelFinding:
    finding_id: str
    component: str
    severity: str
    title: str
    detail: str
    evidence: Mapping[str, Any] = field(default_factory=dict)
    repairable: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class KernelSelfDoctor:
    """Read-only diagnostic facade over KernelHealthMonitor."""

    def __init__(self, kernel: Any) -> None:
        self._kernel = kernel

    def diagnose(self) -> dict[str, Any]:
        report = self._kernel.health.report()
        checks = report.get("checks", {})
        findings: list[KernelFinding] = []
        for component, raw in sorted(checks.items()):
            if not isinstance(raw, Mapping):
                continue
            ok = raw.get("ok") is True
            if ok:
                continue
            # A missing optional sandbox blocks plugin execution but is not a
            # failure of the metadata-only core. Keep that distinction explicit.
            if component == "execution" and raw.get("mode") == "metadata_only":
                severity, title = "info", "Plugin execution is disabled"
            elif component in {"sqlite", "audit_chain"}:
                severity, title = "critical", f"{component} integrity check failed"
            elif component in {"module_dependencies", "capability_grants"}:
                severity, title = "high", f"{component.replace('_', ' ')} requires attention"
            elif component == "execution":
                severity, title = "high", "Execution isolation is not verified"
            else:
                severity, title = "medium", f"{component.replace('_', ' ')} check failed"
            evidence = dict(raw)
            stable = json.dumps(
                {"component": component, "evidence": evidence},
                sort_keys=True, separators=(",", ":"), default=str,
            )
            finding_id = hashlib.sha256(stable.encode("utf-8")).hexdigest()[:16]
            findings.append(KernelFinding(
                finding_id=finding_id,
                component=component,
                severity=severity,
                title=title,
                detail=str(raw.get("reason") or raw.get("error") or "Health check did not pass."),
                evidence=evidence,
                repairable=False,
            ))
        findings.sort(key=lambda item: (_SEVERITY_ORDER[item.severity], item.component, item.finding_id))
        return {
            "status": report.get("status", "unknown"),
            "healthy": report.get("ok") is True,
            "diagnostic_mode": "read_only",
            "findings": [item.to_dict() for item in findings],
            "finding_count": len(findings),
        }
