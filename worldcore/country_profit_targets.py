"""Country-specific commercial target calculations, offline and provider-neutral.

All figures are planning assumptions, not forecasts, revenue events or guaranteed
profits. No network, billing, tracking, or marketing actions occur here.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation


def _amount(value: object, name: str) -> Decimal:
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"Invalid {name}") from exc
    if not result.is_finite() or result < 0 or result > Decimal("1000000000000"):
        raise ValueError(f"{name} must be finite and nonnegative")
    return result


@dataclass(frozen=True)
class CountryProfitTarget:
    country_code: str
    currency: str
    paying_customers_target: int = 50
    average_subscription_price: Decimal = Decimal("0")
    plugin_sales_volume: Decimal = Decimal("0")
    plugin_commission_rate: Decimal = Decimal("0.15")
    earning_orders_volume: Decimal = Decimal("0")
    earning_commission_rate: Decimal = Decimal("0.05")
    estimated_monthly_costs: Decimal = Decimal("0")

    def __post_init__(self) -> None:
        for name, value in (("country_code", self.country_code), ("currency", self.currency)):
            expected = 2 if name == "country_code" else 3
            if not isinstance(value, str) or len(value) != expected or not value.isascii() or not value.isalpha() or value != value.upper():
                raise ValueError(f"{name} must be uppercase ASCII alphabetic length {expected}")
        if isinstance(self.paying_customers_target, bool) or not isinstance(self.paying_customers_target, int) or not 1 <= self.paying_customers_target <= 1000000:
            raise ValueError("paying_customers_target must be an integer from 1 to 1000000")
        for name in ("average_subscription_price", "plugin_sales_volume", "earning_orders_volume", "estimated_monthly_costs"):
            object.__setattr__(self, name, _amount(getattr(self, name), name))
        for name in ("plugin_commission_rate", "earning_commission_rate"):
            value = _amount(getattr(self, name), name)
            if value > 1:
                raise ValueError(f"{name} must be at most 1")
            object.__setattr__(self, name, value)

    def monthly_scenario(self) -> dict[str, str | int]:
        subscriptions = self.paying_customers_target * self.average_subscription_price
        plugin_commission = self.plugin_sales_volume * self.plugin_commission_rate
        earning_commission = self.earning_orders_volume * self.earning_commission_rate
        gross = subscriptions + plugin_commission + earning_commission
        net = gross - self.estimated_monthly_costs
        def fmt(value: Decimal) -> str:
            return str(value.quantize(Decimal("0.01")))
        return {
            "country_code": self.country_code,
            "currency": self.currency,
            "paying_customers_target": self.paying_customers_target,
            "subscription_revenue": fmt(subscriptions),
            "plugin_commission_revenue": fmt(plugin_commission),
            "earning_commission_revenue": fmt(earning_commission),
            "gross_revenue": fmt(gross),
            "estimated_costs": fmt(self.estimated_monthly_costs),
            "estimated_operating_result_before_tax": fmt(net),
            "notice": "Illustrative assumptions, not a forecast or guaranteed profit. Excludes unentered taxes, refunds and fees.",
        }
