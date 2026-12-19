import pytest

from worldcore.commerce_unit_economics import UnitEconomicsError, evaluate_unit_economics


def test_profitable_quote_meets_margin_floor_and_computes_break_even():
    result = evaluate_unit_economics(
        price_minor=2000, direct_cost_minor=500,
        infrastructure_cost_minor=100, support_cost_minor=100,
        processor_fixed_fee_minor=20, processor_fee_bps=200,
        target_margin_bps=5000, monthly_fixed_overhead_minor=5000,
    )
    assert result["sellable_by_economics"] is True
    assert result["contribution_minor"] == 1240
    assert result["contribution_margin_bps"] == 6200
    assert result["break_even_customers_per_period"] == 5


def test_below_floor_quote_is_rejected_and_minimum_price_is_returned():
    result = evaluate_unit_economics(
        price_minor=1000, direct_cost_minor=600,
        processor_fee_bps=300, target_margin_bps=4000,
    )
    assert result["status"] == "price_below_margin_floor"
    assert result["sellable_by_economics"] is False
    assert result["minimum_price_minor"] > 1000
    assert result["price_shortfall_minor"] == result["minimum_price_minor"] - 1000


def test_processor_fee_rounding_uses_minor_units():
    result = evaluate_unit_economics(
        price_minor=101, direct_cost_minor=0, processor_fee_bps=100,
        target_margin_bps=0,
    )
    assert result["costs"]["processor_variable_minor"] == 2


def test_zero_contribution_does_not_claim_break_even():
    result = evaluate_unit_economics(
        price_minor=100, direct_cost_minor=100,
        monthly_fixed_overhead_minor=1, target_margin_bps=0,
    )
    assert result["break_even_customers_per_period"] is None
    assert result["sellable_by_economics"] is True


@pytest.mark.parametrize("kwargs", [
    {"price_minor": True, "direct_cost_minor": 1},
    {"price_minor": 0, "direct_cost_minor": 1},
    {"price_minor": 100, "direct_cost_minor": -1},
    {"price_minor": 100, "direct_cost_minor": 1, "processor_fee_bps": 10000},
    {"price_minor": 100, "direct_cost_minor": 1, "target_margin_bps": 9001},
    {"price_minor": 100, "direct_cost_minor": 1, "processor_fee_bps": 5000,
     "target_margin_bps": 5000},
])
def test_invalid_economic_inputs_are_rejected(kwargs):
    with pytest.raises(UnitEconomicsError):
        evaluate_unit_economics(**kwargs)
