"""Evidence-based business value measurement for OMEGA deployments.

Calculates customer-specific outcomes from supplied measurements. It does not
estimate competitor performance or make unsupported market claims.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from typing import Any


@dataclass(frozen=True)
class ValueSnapshot:
    """Measurements for one observation window."""
    total_cost: float
    labor_hours: float
    cycle_time_hours: float
    completed_tasks: int
    error_count: int
    period_days: float

    def validate(self) -> None:
        numeric = (self.total_cost, self.labor_hours, self.cycle_time_hours, self.period_days)
        if any(isinstance(v, bool) or not isinstance(v, (int, float))
               or not isfinite(v) or v < 0 for v in numeric):
            raise ValueError("snapshot measurements must be finite non-negative numbers")
        if self.period_days <= 0:
            raise ValueError("period_days must be greater than zero")
        if isinstance(self.completed_tasks, bool) or not isinstance(self.completed_tasks, int) or self.completed_tasks < 0:
            raise ValueError("completed_tasks must be a non-negative integer")
        if isinstance(self.error_count, bool) or not isinstance(self.error_count, int) or self.error_count < 0:
            raise ValueError("error_count must be a non-negative integer")
        if self.error_count > self.completed_tasks:
            raise ValueError("error_count cannot exceed completed_tasks")


@dataclass(frozen=True)
class ValueCase:
    baseline: ValueSnapshot
    current: ValueSnapshot
    currency: str = "EUR"
    monthly_platform_fee: float = 0.0
    one_time_implementation_cost: float = 0.0
    evidence_references: tuple[str, ...] = ()


class OmegaValueEngine:
    """Produces an auditable before/after value report for a customer pilot."""

    @staticmethod
    def _monthly(value: float, days: float) -> float:
        return value / days * 30.4375

    def evaluate(self, case: ValueCase) -> dict[str, Any]:
        case.baseline.validate()
        case.current.validate()
        if (not isinstance(case.currency, str) or case.currency != case.currency.strip().upper()
                or not (3 <= len(case.currency) <= 8)):
            raise ValueError("currency must be an uppercase currency code")
        for name, value in (
            ("monthly_platform_fee", case.monthly_platform_fee),
            ("one_time_implementation_cost", case.one_time_implementation_cost),
        ):
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value) or value < 0:
                raise ValueError(f"{name} must be a finite non-negative number")
        if not isinstance(case.evidence_references, tuple) or any(
            not isinstance(item, str) or not item.strip() for item in case.evidence_references
        ):
            raise ValueError("evidence_references must be a tuple of non-empty strings")

        b, c = case.baseline, case.current
        b_cost, c_cost = self._monthly(b.total_cost, b.period_days), self._monthly(c.total_cost, c.period_days)
        b_hours, c_hours = self._monthly(b.labor_hours, b.period_days), self._monthly(c.labor_hours, c.period_days)
        b_volume, c_volume = self._monthly(b.completed_tasks, b.period_days), self._monthly(c.completed_tasks, c.period_days)
        b_errors = b.error_count / b.completed_tasks if b.completed_tasks else 0.0
        c_errors = c.error_count / c.completed_tasks if c.completed_tasks else 0.0
        gross = b_cost - c_cost
        net = gross - case.monthly_platform_fee
        annual_net = net * 12 - case.one_time_implementation_cost
        payback = case.one_time_implementation_cost / net if net > 0 else None
        measured = bool(case.evidence_references) and b.completed_tasks > 0 and c.completed_tasks > 0

        return {
            "status": "measurement_recorded" if measured else "measurement_incomplete",
            "claim_policy": (
                "Measurements and evidence references are recorded; verify source records and obtain customer validation before making public claims."
                if measured else
                "Do not present savings or performance improvements as verified claims until evidence and valid samples are supplied."
            ),
            "currency": case.currency,
            "monthly": {
                "baseline_operating_cost": round(b_cost, 2),
                "current_operating_cost": round(c_cost, 2),
                "gross_cost_savings": round(gross, 2),
                "platform_fee": round(case.monthly_platform_fee, 2),
                "net_savings": round(net, 2),
                "labor_hours_saved": round(b_hours - c_hours, 2),
                "completed_tasks_delta": round(c_volume - b_volume, 2),
                "error_rate_before": round(b_errors, 6),
                "error_rate_after": round(c_errors, 6),
                "error_rate_change": round(c_errors - b_errors, 6),
            },
            "annual_net_benefit_after_implementation": round(annual_net, 2),
            "payback_months": round(payback, 2) if payback is not None else None,
            "evidence_references": list(case.evidence_references),
            "limitations": [
                "Comparison is only as reliable as supplied measurements and comparable observation windows.",
                "No competitor benchmark or market-wide superiority is inferred.",
                "Negative savings and adverse outcomes are reported without being hidden.",
            ],
        }
