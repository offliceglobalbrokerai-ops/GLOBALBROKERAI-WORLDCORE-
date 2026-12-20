"""Run locally: pytest -q tests/test_growth_planning.py. No GitHub Actions."""
from decimal import Decimal

import pytest

from worldcore.growth_planning import CountryLaunchTarget


def test_fifty_at_five_percent():
    target = CountryLaunchTarget("CZ")
    assert target.required_qualified_leads() == 1000
    assert target.summary()["target_paying"] == 50


def test_round_up():
    assert CountryLaunchTarget("DE", 50, Decimal("0.03")).required_qualified_leads() == 1667


@pytest.mark.parametrize("code", ["cz", "CZE", "1A", "", "ČR"])
def test_invalid_country(code):
    with pytest.raises(ValueError):
        CountryLaunchTarget(code)


@pytest.mark.parametrize("rate", ["0", "-0.1", "1.1", "NaN", "Infinity"])
def test_invalid_rate(rate):
    with pytest.raises(ValueError):
        CountryLaunchTarget("CZ", 50, Decimal(rate))


def test_invalid_target():
    with pytest.raises(ValueError):
        CountryLaunchTarget("CZ", 0)
