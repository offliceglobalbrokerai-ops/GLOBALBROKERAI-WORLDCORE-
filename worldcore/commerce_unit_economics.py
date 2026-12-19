"""Deterministic unit-economics guard for commercial offers.

All money values are integer minor units in one currency and one billing period.
Taxes, refunds, chargebacks, acquisition costs and real processor settlement must
be modelled by the caller when applicable; this module never charges customers.
"""
from __future__ import annotations

from typing import Any


class UnitEconomicsError(ValueError):
    """Invalid commercial assumptions or a price below the configured margin floor."""


def _minor(value: int, field: str, *, allow_zero: bool = True) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise UnitEconomicsError(f"{field} must be an integer minor-unit amount")
    if value < (0 if allow_zero else 1):
        raise UnitEconomicsError(f"{field} must be {'non-negative' if allow_zero else 'positive'}")
    return value


def _bps(value: int, field: str, *, maximum: int = 9999) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= maximum:
        raise UnitEconomicsError(f"{field} must be basis points from 0 to {maximum}")
    return value


def evaluate_unit_economics(
    *,
    price_minor: int,
    direct_cost_minor: int,
    infrastructure_cost_minor: int = 0,
    support_cost_minor: int = 0,
    processor_fixed_fee_minor: int = 0,
    processor_fee_bps: int = 0,
    target_margin_bps: int = 3000,
    monthly_fixed_overhead_minor: int = 0,
) -> dict[str, Any]:
    """Evaluate one sale and calculate the minimum viable price and break-even volume.

    The margin floor is contribution margin after listed direct costs and payment
    processing, before taxes and any omitted costs. A rejected quote is not a
    statement that the business as a whole is profitable or solvent.
    """
    price = _minor(price_minor, "price_minor", allow_zero=False)
    direct = _minor(direct_cost_minor, "direct_cost_minor")
    infrastructure = _minor(infrastructure_cost_minor, "infrastructure_cost_minor")
    support = _minor(support_cost_minor, "support_cost_minor")
    fixed_fee = _minor(processor_fixed_fee_minor, "processor_fixed_fee_minor")
    overhead = _minor(monthly_fixed_overhead_minor, "monthly_fixed_overhead_minor")
    fee_bps = _bps(processor_fee_bps, "processor_fee_bps")
    margin_bps = _bps(target_margin_bps, "target_margin_bps", maximum=9000)
    if fee_bps + margin_bps >= 10000:
        raise UnitEconomicsError("processor fee plus target margin must be below 10000 basis points")

    total_cost = direct + infrastructure + support
    processor_fee = (price * fee_bps + 9999) // 10000
    total_variable_cost = total_cost + fixed_fee + processor_fee
    contribution = price - total_variable_cost
    actual_margin_bps = (contribution * 10000 // price)
    denominator = 10000 - fee_bps - margin_bps
    numerator = (total_cost + fixed_fee) * 10000
    minimum_price = (numerator + denominator - 1) // denominator
    passes = contribution >= 0 and actual_margin_bps >= margin_bps
    break_even_customers = (
        (overhead + contribution - 1) // contribution if overhead and contribution > 0
        else (0 if overhead == 0 else None)
    )
    return {
        "status": "margin_floor_met" if passes else "price_below_margin_floor",
        "sellable_by_economics": passes,
        "currency_amount_unit": "minor_units",
        "price_minor": price,
        "costs": {
            "direct_minor": direct,
            "infrastructure_minor": infrastructure,
            "support_minor": support,
            "processor_fixed_minor": fixed_fee,
            "processor_variable_minor": processor_fee,
            "total_minor": total_variable_cost,
        },
        "contribution_minor": contribution,
        "contribution_margin_bps": actual_margin_bps,
        "target_margin_bps": margin_bps,
        "minimum_price_minor": minimum_price,
        "price_shortfall_minor": max(0, minimum_price - price),
        "monthly_fixed_overhead_minor": overhead,
        "break_even_customers_per_period": break_even_customers,
        "excluded_costs": ["taxes", "refunds", "chargebacks", "customer_acquisition",
                           "unlisted operations", "financing and corporate overhead"],
        "notice": "Economic screening only; not a profit guarantee, tax calculation, or payment authorization.",
    }
