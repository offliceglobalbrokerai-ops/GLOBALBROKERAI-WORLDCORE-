"""Tests for permanent FREE plan and transparent external costs."""
import pytest

from worldcore.personal.entitlements import (
    ExternalCostQuote,
    PlanTier,
    authorize_external_cost,
    authorize_feature,
    authorize_local_action,
    get_plan,
)


def test_free_is_permanent_and_costs_zero():
    plan = get_plan(PlanTier.FREE)
    assert plan.permanent is True
    assert plan.price_minor == 0
    assert plan.currency == "EUR"


def test_paid_plan_prices_remain_unconfigured_until_approved():
    assert get_plan(PlanTier.PRO).price_minor is None
    assert get_plan(PlanTier.BUSINESS).price_minor is None


def test_free_has_no_numeric_local_action_or_navigation_quota():
    plan = get_plan("free")
    assert plan.unlimited_local_actions is True
    assert plan.unlimited_module_navigation is True
    # Repeated checks model repeated local actions; no usage counter exists.
    for _ in range(10_000):
        assert authorize_local_action("free").allowed


def test_free_includes_core_personal_features():
    for feature in (
        "assistant.basic",
        "voice.basic",
        "calendar.basic",
        "documents.basic",
        "math.basic",
        "security.basic",
        "localization",
        "data.export",
    ):
        assert authorize_feature("free", feature).allowed


def test_free_does_not_unlock_advanced_paid_features():
    assert not authorize_feature("free", "assistant.advanced").allowed
    assert not authorize_feature("free", "team.workspace").allowed


def test_external_billable_action_requires_explicit_acceptance():
    quote = ExternalCostQuote(
        provider="Example API",
        description="One externally billed operation",
        amount_minor=12,
        currency="EUR",
    )
    assert not authorize_external_cost(quote, user_accepted=False).allowed
    assert authorize_external_cost(quote, user_accepted=True).allowed


@pytest.mark.parametrize(
    "kwargs",
    [
        {"provider": "", "description": "operation", "amount_minor": 1, "currency": "EUR"},
        {"provider": "provider", "description": "", "amount_minor": 1, "currency": "EUR"},
        {"provider": "provider", "description": "operation", "amount_minor": -1, "currency": "EUR"},
        {"provider": "provider", "description": "operation", "amount_minor": 1, "currency": "EU"},
    ],
)
def test_invalid_external_quote_is_rejected(kwargs):
    with pytest.raises(ValueError):
        ExternalCostQuote(**kwargs)
