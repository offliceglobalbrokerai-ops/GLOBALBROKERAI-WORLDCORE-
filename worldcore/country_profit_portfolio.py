"""Offline per-country profit scenario model. No sales or earnings are guaranteed.

All inputs are hypothetical until replaced by verified business data. Amounts
must be entered in each country's specified currency; no FX conversion occurs.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

MONEY = Decimal("0.01")


def number(value: object, label: str, maximum: str = "1000000000000") -> Decimal:
    try:
        n = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"Invalid {label}") from exc
    if not n.is_finite() or n < 0 or n > Decimal(maximum):
        raise ValueError(f"{label} must be finite, nonnegative and within range")
    return n


def money(value: Decimal) -> str:
    return str(value.quantize(MONEY, rounding=ROUND_HALF_UP))


@dataclass(frozen=True)
class CountryProfitScenario:
    country: str
    currency: str
    customers: int = 50
    subscription_price: Decimal = Decimal("29")
    plugin_gmv: Decimal = Decimal("0")
    earning_gmv: Decimal = Decimal("0")
    plugin_fee_rate: Decimal = Decimal("0.15")
    earning_fee_rate: Decimal = Decimal("0.05")
    refund_rate: Decimal = Decimal("0")
    payment_fee_rate: Decimal = Decimal("0")
    payment_fixed_fee: Decimal = Decimal("0")
    payment_transactions: int = 0
    ai_compute_cost: Decimal = Decimal("0")
    hosting_cost: Decimal = Decimal("0")
    support_cost: Decimal = Decimal("0")
    marketing_cost: Decimal = Decimal("0")
    other_cost: Decimal = Decimal("0")
    tax_reserve_rate: Decimal = Decimal("0")

    def __post_init__(self) -> None:
        for label, code, size in (("country", self.country, 2), ("currency", self.currency, 3)):
            if not isinstance(code, str) or len(code) != size or not code.isascii() or not code.isalpha() or code != code.upper():
                raise ValueError(f"{label} must be uppercase alphabetic code of length {size}")
        for label in ("customers", "payment_transactions"):
            value = getattr(self, label)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0 or value > 1000000:
                raise ValueError(f"{label} must be integer between 0 and 1000000")
        for label in ("subscription_price", "plugin_gmv", "earning_gmv", "payment_fixed_fee", "ai_compute_cost", "hosting_cost", "support_cost", "marketing_cost", "other_cost"):
            object.__setattr__(self, label, number(getattr(self, label), label))
        for label in ("plugin_fee_rate", "earning_fee_rate", "refund_rate", "payment_fee_rate", "tax_reserve_rate"):
            object.__setattr__(self, label, number(getattr(self, label), label, "1"))

    def calculate(self) -> dict[str, object]:
        subscription = self.customers * self.subscription_price
        plugin = self.plugin_gmv * self.plugin_fee_rate
        earning = self.earning_gmv * self.earning_fee_rate
        gross = subscription + plugin + earning
        refunds = gross * self.refund_rate
        # Payment processing cost is charged on modeled platform revenue, not total marketplace GMV.
        processing = gross * self.payment_fee_rate + self.payment_transactions * self.payment_fixed_fee
        costs = sum((self.ai_compute_cost, self.hosting_cost, self.support_cost, self.marketing_cost, self.other_cost), Decimal("0"))
        before_tax = gross - refunds - processing - costs
        tax_reserve = max(before_tax, Decimal("0")) * self.tax_reserve_rate
        return {
            "country": self.country, "currency": self.currency, "customers": self.customers,
            "subscriptions": money(subscription), "plugin_commission": money(plugin),
            "earning_commission": money(earning), "gross_platform_revenue": money(gross),
            "estimated_refunds": money(refunds), "estimated_payment_fees": money(processing),
            "other_operating_costs": money(costs), "result_before_tax": money(before_tax),
            "illustrative_tax_reserve": money(tax_reserve),
            "result_after_reserve": money(before_tax - tax_reserve),
            "note": "Scenario only; tax reserve is not a statutory tax calculation. Enter country-specific costs, actual fees and refund rates. Marketplace GMV is not platform revenue.",
        }


def country_portfolio(scenarios: list[CountryProfitScenario]) -> dict[str, object]:
    """Report country results separately and totals only within the same currency."""
    countries = [item.calculate() for item in scenarios]
    seen: set[str] = set()
    totals: dict[str, Decimal] = {}
    for result in countries:
        code = str(result["country"])
        if code in seen:
            raise ValueError("Duplicate country; provide one scenario per country")
        seen.add(code)
        currency = str(result["currency"])
        totals[currency] = totals.get(currency, Decimal("0")) + Decimal(str(result["result_after_reserve"]))
    return {"countries": countries, "totals_by_currency": {code: money(value) for code, value in sorted(totals.items())}, "notice": "No cross-currency total without explicit verified FX rates."}
