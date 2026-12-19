import pytest

from worldcore.commerce_revenue_analytics import RevenueAnalyticsError, build_revenue_report

START = "2026-01-01T00:00:00Z"
END = "2026-02-01T00:00:00Z"


def event(kind, amount, **extra):
    return {"event_type": kind, "amount_minor": amount, "currency_code": "EUR",
            "occurred_at": "2026-01-15T12:00:00Z", **extra}


def test_revenue_report_reconciles_payments_refunds_and_costs():
    report = build_revenue_report([
        event("payment", 10000, transaction_id="p1", customer_id="c1"),
        event("payment", 5000, transaction_id="p2", customer_id="c2"),
        event("refund", 2000, transaction_id="p1", customer_id="c1"),
        event("direct_cost", 3000, event_id="d1"),
        event("acquisition_cost", 4000, event_id="a1"),
    ], currency_code="EUR", period_start=START, period_end=END, monthly_churn_bps=500)
    assert report["gross_collected_minor"] == 15000
    assert report["refunds_minor"] == 2000
    assert report["net_collected_minor"] == 13000
    assert report["contribution_after_direct_cost_minor"] == 10000
    assert report["arpu_minor"] == 6500
    assert report["blended_cac_minor"] == 2000
    assert report["ltv_minor_estimate"] == 130000


def test_out_of_period_events_are_excluded():
    row = event("payment", 1000, transaction_id="p1", customer_id="c1")
    row["occurred_at"] = "2026-02-01T00:00:00Z"
    result = build_revenue_report([row], currency_code="EUR",
                                  period_start=START, period_end=END)
    assert result["payment_count"] == 0
    assert result["net_collected_minor"] == 0


@pytest.mark.parametrize("events", [
    [event("payment", 100, transaction_id="p", customer_id="c"),
     event("payment", 100, transaction_id="p", customer_id="c")],
    [event("refund", 10, transaction_id="missing", customer_id="c")],
    [event("payment", 100, transaction_id="p", customer_id="c"),
     event("refund", 101, transaction_id="p", customer_id="c")],
    [event("payment", 100, transaction_id="p", customer_id="c"),
     event("refund", 10, transaction_id="p", customer_id="other")],
    [event("direct_cost", 100, event_id="x"),
     event("direct_cost", 100, event_id="x")],
])
def test_inconsistent_events_are_rejected(events):
    with pytest.raises(RevenueAnalyticsError):
        build_revenue_report(events, currency_code="EUR",
                             period_start=START, period_end=END)


def test_mixed_currency_and_naive_timestamps_are_rejected():
    row = event("payment", 100, transaction_id="p", customer_id="c")
    row["currency_code"] = "USD"
    with pytest.raises(RevenueAnalyticsError):
        build_revenue_report([row], currency_code="EUR",
                             period_start=START, period_end=END)
    row["currency_code"] = "EUR"
    row["occurred_at"] = "2026-01-15T12:00:00"
    with pytest.raises(RevenueAnalyticsError):
        build_revenue_report([row], currency_code="EUR",
                             period_start=START, period_end=END)


def test_negative_or_invalid_churn_is_rejected():
    with pytest.raises(RevenueAnalyticsError):
        build_revenue_report([], currency_code="EUR", period_start=START,
                             period_end=END, monthly_churn_bps=0)
