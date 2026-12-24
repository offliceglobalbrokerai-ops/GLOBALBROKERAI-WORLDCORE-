"""Read-only diagnostic interpretation layer for the WORLDCORE kernel."""
from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from worldcore.kernel.prioritization import KernelFindingPrioritizer


class KernelSelfDoctor:
    """Turns the kernel health snapshot into prioritized, actionable findings.

    This component is deliberately read-only. It never changes configuration,
    module state, grants, files, or the database.
    """

    _CHECK_GUIDANCE = {
        "sqlite": (
            "critical",
            "Kernel database integrity check failed.",
            "Stop writes and investigate SQLite integrity and foreign-key errors "
            "before continuing.",
        ),
        "module_dependencies": (
            "high",
            "One or more modules have missing or inactive dependencies.",
            "Review listed module/dependency pairs; restore or disable affected "
            "modules deliberately.",
        ),
        "capability_grants": (
            "high",
            "Capability grants refer to modules that are not registered.",
            "Review orphaned grants and reconcile them with the module registry.",
        ),
        "audit_chain": (
            "critical",
            "The audit chain could not be verified.",
            "Preserve the database and investigate audit integrity before making changes.",
        ),
    }

    def __init__(self, kernel: Any) -> None:
        self._kernel = kernel
        self._prioritizer = KernelFindingPrioritizer()

    def diagnose(self) -> dict[str, object]:
        """Return a timestamped diagnostic report without performing repairs."""
        generated_at = datetime.now(UTC).isoformat()
        try:
            health = self._kernel.health.report()
        except Exception as exc:
            findings = self._prioritizer.prioritize([
                self._finding(
                    check="health_monitor",
                    severity="critical",
                    title="Kernel health monitor could not complete.",
                    recommendation=(
                        "Inspect the health-monitor exception and the underlying kernel "
                        "components before attempting a repair."
                    ),
                    evidence={"error_type": type(exc).__name__},
                )
            ])
            return {
                "component": "kernel-self-doctor",
                "generated_at": generated_at,
                "status": "diagnostic_error",
                "ok": False,
                "read_only": True,
                "summary": {
                    "checks": 0,
                    "findings": 1,
                    "critical": 1,
                    "high": 0,
                    "medium": 0,
                    "low": 0,
                    "info": 0,
                },
                "priority_summary": self._priority_summary(findings),
                "findings": findings,
                "health": None,
            }

        checks = health.get("checks", {})
        findings: list[dict[str, object]] = []
        if not isinstance(checks, dict):
            checks = {}
            findings.append(self._finding(
                check="health_report",
                severity="critical",
                title="Kernel health monitor returned an invalid report.",
                recommendation=(
                    "Inspect the health-monitor output contract and correct the report producer."
                ),
                evidence={"expected": "checks mapping"},
            ))
        else:
            for check_name, result in sorted(checks.items()):
                if not isinstance(result, dict):
                    findings.append(self._finding(
                        check=str(check_name),
                        severity="high",
                        title="A health check returned an invalid result.",
                        recommendation=(
                            "Inspect the check implementation and ensure it returns "
                            "a structured result."
                        ),
                        evidence={"result_type": type(result).__name__},
                    ))
                    continue
                if result.get("ok") is True:
                    continue

                # Sandbox execution is optional. Its absence is informational,
                # never misrepresented as a failure of the metadata kernel.
                if check_name == "execution" and result.get("mode") in {
                    "metadata_only",
                    "disabled",
                    "external_launcher_unverified",
                    "external_launcher_reviewed_but_unverified",
                }:
                    findings.append(self._finding(
                        check="execution",
                        severity="info",
                        title="Isolated plugin execution is not verified as available.",
                        recommendation=(
                            "Keep untrusted plugin execution disabled until an operator-reviewed "
                            "OS isolation launcher and enforcement controls are "
                            "independently verified."
                        ),
                        evidence=self._safe_evidence(result),
                    ))
                    continue

                severity, title, recommendation = self._CHECK_GUIDANCE.get(
                    str(check_name),
                    (
                        "medium",
                        f"Health check '{check_name}' reported a problem.",
                        "Review the check evidence and resolve the underlying condition.",
                    ),
                )
                findings.append(self._finding(
                    check=str(check_name),
                    severity=severity,
                    title=title,
                    recommendation=recommendation,
                    evidence=self._safe_evidence(result),
                ))

        counts = {
            level: sum(item["severity"] == level for item in findings)
            for level in ("critical", "high", "medium", "low", "info")
        }
        blocking = counts["critical"] + counts["high"] + counts["medium"]
        status = "attention_required" if blocking else ("advisory" if findings else "healthy")
        prioritized = self._prioritizer.prioritize(findings)
        return {
            "component": "kernel-self-doctor",
            "generated_at": generated_at,
            "status": status,
            "ok": blocking == 0,
            "read_only": True,
            "summary": {
                "checks": len(checks),
                "findings": len(prioritized),
                **counts,
            },
            "priority_summary": self._priority_summary(prioritized),
            "findings": prioritized,
            "health": health,
        }

    def _priority_summary(self, findings: list[dict[str, object]]) -> dict[str, object]:
        return {
            "model": "fixed-severity-v1",
            "score_semantics": "ordinal ranking; not probability or percentage",
            "counts": self._prioritizer.summarize(findings),
        }

    @staticmethod
    def _safe_evidence(result: dict[str, object]) -> dict[str, object]:
        """Keep diagnostic evidence bounded and avoid echoing arbitrary payloads."""
        allowed = {
            "mode", "reason", "integrity", "foreign_key_errors", "counts",
            "invalid", "orphaned_modules", "sandbox_launcher_configured",
            "sandbox_launcher_config_valid", "sandbox_launcher_operator_reviewed",
            "os_isolation_verified", "cpu_memory_enforcement_verified",
            "process_tree_containment", "error",
        }
        return {key: value for key, value in result.items() if key in allowed}

    @staticmethod
    def _finding(
        *,
        check: str,
        severity: str,
        title: str,
        recommendation: str,
        evidence: dict[str, object],
    ) -> dict[str, object]:
        return {
            "check": check,
            "severity": severity,
            "title": title,
            "recommendation": recommendation,
            "evidence": evidence,
            "automatic_repair": False,
        }
