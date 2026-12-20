from decimal import Decimal

import pytest

from worldcore.country_profit_targets import CountryProfitTarget


def test_country_scenario():
    target = CountryProfitTarget("CZ", "CZK", 50, Decimal("700"), Decimal("10000"), Decimal("0.15"), Decimal("20000"), Decimal("0.05"), Decimal("5000"))
    result = target.monthly_scenario()
    assert result["subscription_revenue"] == "35000.00"
    assert result["plugin_commission_revenue"] == "1500.00"
    assert result["earning_commission_revenue"] == "1000.00"
    assert result["estimated_operating_result_before_tax"] == "32500.00"


def test_default_is_not_a_profit_promise():
    result = CountryProfitTarget("JP", "JPY").monthly_scenario()
    assert result["gross_revenue"] == "0.00"
    assert "not a forecast" in result["notice"]


@pytest.mark.parametrize("kwargs", [{"country_code": "cz", "currency": "CZK"}, {"country_code": "CZ", "currency": "EU"}, {"country_code": "CZ", "currency": "CZK", "paying_customers_target": 0}, {"country_code": "CZ", "currency": "CZK", "average_subscription_price": "NaN"}, {"country_code": "CZ", "currency": "CZK", "plugin_commission_rate": "1.1"}])
def test_rejects_invalid_values(kwargs):
    with pytest.raises(ValueError):
        CountryProfitTarget(**kwargs)
