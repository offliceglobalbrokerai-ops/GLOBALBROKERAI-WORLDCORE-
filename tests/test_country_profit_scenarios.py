from decimal import Decimal

import pytest

from worldcore.country_profit_portfolio import CountryProfitScenario
from worldcore.country_profit_scenarios import compare_country, compare_countries, ScenarioAssumptions


def test_scenario_customer_counts_and_results():
    base = CountryProfitScenario("CZ", "CZK", customers=50, subscription_price=Decimal("700"), hosting_cost=Decimal("1000"))
    result = compare_country(base)["scenarios"]
    assert result["pesimisticky"]["customers"] == 20
    assert result["zakladni"]["customers"] == 50
    assert result["optimisticky"]["customers"] == 80
    assert result["pesimisticky"]["result_before_tax"] == "11680.00"
    assert result["zakladni"]["result_before_tax"] == "33300.00"
    assert result["optimisticky"]["result_before_tax"] == "54540.00"


def test_portfolio_keeps_currencies_separate():
    result = compare_countries([CountryProfitScenario("CZ", "CZK"), CountryProfitScenario("JP", "JPY")])
    assert set(result["totals_by_scenario_and_currency"]["zakladni"]) == {"CZK", "JPY"}


def test_duplicate_country_rejected():
    with pytest.raises(ValueError):
        compare_countries([CountryProfitScenario("CZ", "CZK"), CountryProfitScenario("CZ", "EUR")])


def test_invalid_scenario_assumptions():
    with pytest.raises(ValueError):
        ScenarioAssumptions("bad", Decimal("1"), Decimal("1"), Decimal("1"), Decimal("1.1"))
