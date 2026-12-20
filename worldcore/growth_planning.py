"""Offline country launch planning. No tracking, billing or marketing automation."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_CEILING


@dataclass(frozen=True)
class CountryLaunchTarget:
    country_code: str
    target_paying: int = 50
    lead_to_paid_rate: Decimal = Decimal("0.05")

    def __post_init__(self) -> None:
        code = self.country_code
        if not isinstance(code, str) or len(code) != 2 or not code.isascii() or not code.isalpha() or code != code.upper():
            raise ValueError("country_code must be uppercase ISO alpha-2 format")
        if isinstance(self.target_paying, bool) or not isinstance(self.target_paying, int) or not 1 <= self.target_paying <= 1000000:
            raise ValueError("target_paying must be between 1 and 1000000")
        try:
            rate = Decimal(str(self.lead_to_paid_rate))
        except (InvalidOperation, ValueError) as exc:
            raise ValueError("invalid conversion rate") from exc
        if not rate.is_finite() or not Decimal("0") < rate <= Decimal("1"):
            raise ValueError("lead_to_paid_rate must be greater than zero and at most one")
        object.__setattr__(self, "lead_to_paid_rate", rate)

    def required_qualified_leads(self) -> int:
        return int((Decimal(self.target_paying) / self.lead_to_paid_rate).to_integral_value(rounding=ROUND_CEILING))

    def summary(self) -> dict[str, object]:
        return {
            "country_code": self.country_code,
            "target_paying": self.target_paying,
            "assumed_lead_to_paid_rate": str(self.lead_to_paid_rate),
            "required_qualified_leads": self.required_qualified_leads(),
            "disclaimer": "Arithmetic scenario only. No guarantee of paying customers.",
        }
