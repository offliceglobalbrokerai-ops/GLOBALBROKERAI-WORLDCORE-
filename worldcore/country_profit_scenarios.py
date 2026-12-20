"""Transparent scenario analysis over the existing offline country profit model.

Scenario multipliers are illustrative assumptions, not forecasts. Each country's
currency is preserved. No network, paid API, billing or marketing activity.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from decimal import Decimal, ROUND_HALF_UP

from worldcore.country_profit_portfolio import CountryProfitScenario, country_portfolio


@dataclass(frozen=True)
class ScenarioAssumptions:
    name: str
    customers_multiplier: Decimal
    marketplace_volume_multiplier: Decimal
    cost_multiplier: Decimal
    refund_rate: Decimal

    def __post_init__(self) -> None:
        for field in ("customers_multiplier", "marketplace_volume_multiplier", "cost_multiplier", "refund_rate"):
            value = Decimal(str(getattr(self, field)))
            if not value.is_finite() or value < 0 or value > 10:
                raise ValueError(f"Invalid {field}")
            if field == "refund_rate" and value > 1:
                raise ValueError("Refund rate cannot exceed 1")
            object.__setattr__(self, field, value)


SCENARIOS = (
    ScenarioAssumptions("pesimisticky", Decimal("0.4"), Decimal("0.5"), Decimal("1.2"), Decimal("0.08")),
    ScenarioAssumptions("zakladni", Decimal("1"), Decimal("1"), Decimal("1"), Decimal("0.02")),
    ScenarioAssumptions("optimisticky", Decimal("1.6"), Decimal("1.5"), Decimal("0.9"), Decimal("0.01")),
)


def apply_scenario(base: CountryProfitScenario, assumptions: ScenarioAssumptions) -> CountryProfitScenario:
    """Scale explicit assumptions; never overwrite the original country inputs."""
    def scaled(value: Decimal, multiplier: Decimal) -> Decimal:
        return value * multiplier

    customers = int((Decimal(base.customers) * assumptions.customers_multiplier).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    transactions = int((Decimal(base.payment_transactions) * assumptions.customers_multiplier).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    return replace(
        base,
        customers=customers,
        payment_transactions=transactions,
        plugin_gmv=scaled(base.plugin_gmv, assumptions.marketplace_volume_multiplier),
        earning_gmv=scaled(base.earning_gmv, assumptions.marketplace_volume_multiplier),
        ai_compute_cost=scaled(base.ai_compute_cost, assumptions.cost_multiplier),
        hosting_cost=scaled(base.hosting_cost, assumptions.cost_multiplier),
        support_cost=scaled(base.support_cost, assumptions.cost_multiplier),
        marketing_cost=scaled(base.marketing_cost, assumptions.cost_multiplier),
        other_cost=scaled(base.other_cost, assumptions.cost_multiplier),
        refund_rate=assumptions.refund_rate,
    )


def compare_country(base: CountryProfitScenario) -> dict[str, object]:
    return {
        "country": base.country,
        "currency": base.currency,
        "scenarios": {item.name: apply_scenario(base, item).calculate() for item in SCENARIOS},
        "assumptions": {item.name: {
            "customers_multiplier": str(item.customers_multiplier),
            "marketplace_volume_multiplier": str(item.marketplace_volume_multiplier),
            "cost_multiplier": str(item.cost_multiplier),
            "refund_rate": str(item.refund_rate),
        } for item in SCENARIOS},
        "notice": "Hypothetical scenarios, not probabilities, projections or guaranteed profit.",
    }


def compare_countries(bases: list[CountryProfitScenario]) -> dict[str, object]:
    """Compare multiple countries without adding different currencies together."""
    if len({base.country for base in bases}) != len(bases):
        raise ValueError("Duplicate country")
    return {
        "countries": [compare_country(base) for base in bases],
        "totals_by_scenario_and_currency": {
            item.name: country_portfolio([apply_scenario(base, item) for base in bases])["totals_by_currency"]
            for item in SCENARIOS
        },
        "notice": "No cross-currency total without verified FX rates.",
    }
