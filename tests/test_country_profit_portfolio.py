from decimal import Decimal

import pytest

from worldcore.country_profit_portfolio import CountryProfitScenario, country_portfolio


def test_scenario_with_costs():
    result = CountryProfitScenario(
        "CZ", "CZK", customers=50, subscription_price=Decimal("700"),
        plugin_gmv=Decimal("10000"), earning_gmv=Decimal("20000"),
        refund_rate=Decimal("0.02"), payment_fee_rate=Decimal("0.01"),
        payment_fixed_fee=Decimal("5"), payment_transactions=50,
        hosting_cost=Decimal("2000"), support_cost=Decimal("1000"),
        tax_reserve_rate=Decimal("0.1"),
    ).calculate()
    assert result["gross_platform_revenue"] == "37500.00"
    assert result["estimated_refunds"] == "750.00"
    assert result["estimated_payment_fees"] == "625.00"
    assert result["result_before_tax"] == "33125.00"
    assert result["result_after_reserve"] == "29812.50"


def test_currencies_not_mixed():
    portfolio = country_portfolio([CountryProfitScenario("CZ", "CZK"), CountryProfitScenario("JP", "JPY")])
    assert portfolio["totals_by_currency"] == {"CZK": "1450.00", "JPY": "1450.00"}


def test_duplicate_country_rejected():
    with pytest.raises(ValueError):
        country_portfolio([CountryProfitScenario("CZ", "CZK"), CountryProfitScenario("CZ", "EUR")])


@pytest.mark.parametrize("kwargs", [
    {"country": "cz", "currency": "CZK"},
    {"country": "CZ", "currency": "EU"},
    {"country": "CZ", "currency": "CZK", "customers": -1},
    {"country": "CZ", "currency": "CZK", "subscription_price": "NaN"},
    {"country": "CZ", "currency": "CZK", "refund_rate": "1.1"},
])
def test_invalid_values(kwargs):
    with pytest.raises(ValueError):
        CountryProfitScenario(**kwargs)
