"""Revenue analytics over caller-supplied, reconciled commercial events.

This module is an analytics layer, not a payment processor or accounting ledger.
Only provider-reconciled events should be supplied. Amounts are integer minor units,
and every report is restricted to one currency and one reporting period.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Iterable


class RevenueAnalyticsError(ValueError):
    """Invalid or inconsistent revenue event data."""


def _date(value: str, field: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise RevenueAnalyticsError(f"{field} must be an ISO-8601 timestamp")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise RevenueAnalyticsError(f"{field} must be an ISO-8601 timestamp") from exc
    if parsed.tzinfo is None:
        raise RevenueAnalyticsError(f"{field} must include a timezone")
    return parsed.astimezone(timezone.utc)


def _amount(value: int, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise RevenueAnalyticsError(f"{field} must be a non-negative integer minor-unit amount")
    return value


def build_revenue_report(
    events: Iterable[dict[str, Any]],
    *,
    currency_code: str,
    period_start: str,
    period_end: str,
    monthly_churn_bps: int | None = None,
) -> dict[str, Any]:
    """Summarize paid/refunded transactions and costs without treating invoices as cash.

    Event types: payment, refund, direct_cost, acquisition_cost.
    Payments/refunds must reference a stable transaction_id and customer_id.
    Refunds cannot exceed the referenced payment total in the supplied period data.
    Costs must include an event_id and may optionally include customer_id.
    All events are included only when their occurred_at timestamp is in [start, end).
    """
    currency = currency_code.strip().upper()
    if len(currency) != 3 or not currency.isalpha() or not currency.isascii():
        raise RevenueAnalyticsError("currency_code must be a three-letter currency code")
    start, end = _date(period_start, "period_start"), _date(period_end, "period_end")
    if end <= start:
        raise RevenueAnalyticsError("period_end must be later than period_start")
    if monthly_churn_bps is not None and (
        isinstance(monthly_churn_bps, bool) or not isinstance(monthly_churn_bps, int)
        or not 1 <= monthly_churn_bps <= 9999
    ):
        raise RevenueAnalyticsError("monthly_churn_bps must be an integer from 1 to 9999")

    payments: dict[str, dict[str, Any]] = {}
    refunds: dict[str, int] = defaultdict(int)
    seen_events: set[str] = set()
    direct_cost = acquisition_cost = 0
    customer_acquisition: dict[str, int] = defaultdict(int)
    paid_customers: set[str] = set()
    paid_total = 0

    for raw in events:
        if not isinstance(raw, dict):
            raise RevenueAnalyticsError("Each event must be an object")
        event_type = raw.get("event_type")
        occurred = _date(raw.get("occurred_at"), "occurred_at")
        if not start <= occurred < end:
            continue
        if raw.get("currency_code", "").strip().upper() != currency:
            raise RevenueAnalyticsError("Mixed currencies are not allowed in one report")
        amount = _amount(raw.get("amount_minor"), "amount_minor")
        if event_type in {"payment", "refund"}:
            transaction_id = raw.get("transaction_id")
            customer_id = raw.get("customer_id")
            if not isinstance(transaction_id, str) or not transaction_id.strip():
                raise RevenueAnalyticsError("Payment/refund requires transaction_id")
            if not isinstance(customer_id, str) or not customer_id.strip():
                raise RevenueAnalyticsError("Payment/refund requires customer_id")
            transaction_id = transaction_id.strip()
            if event_type == "payment":
                if transaction_id in payments:
                    raise RevenueAnalyticsError("Duplicate payment transaction_id")
                if amount == 0:
                    raise RevenueAnalyticsError("Payment amount must be positive")
                payments[transaction_id] = {"amount": amount, "customer": customer_id.strip()}
                paid_total += amount
                paid_customers.add(customer_id.strip())
            else:
                if transaction_id not in payments:
                    raise RevenueAnalyticsError("Refund must reference a payment in the reporting period")
                if payments[transaction_id]["customer"] != customer_id.strip():
                    raise RevenueAnalyticsError("Refund customer does not match payment")
                refunds[transaction_id] += amount
                if refunds[transaction_id] > payments[transaction_id]["amount"]:
                    raise RevenueAnalyticsError("Refund total exceeds original payment")
        elif event_type in {"direct_cost", "acquisition_cost"}:
            event_id = raw.get("event_id")
            if not isinstance(event_id, str) or not event_id.strip():
                raise RevenueAnalyticsError("Cost event requires event_id")
            if event_id in seen_events:
                raise RevenueAnalyticsError("Duplicate cost event_id")
            seen_events.add(event_id)
            if event_type == "direct_cost":
                direct_cost += amount
            else:
                acquisition_cost += amount
                customer_id = raw.get("customer_id")
                if customer_id:
                    customer_acquisition[customer_id] += amount
        else:
            raise RevenueAnalyticsError("Unsupported event_type")

    refund_total = sum(refunds.values())
    net_revenue = paid_total - refund_total
    contribution = net_revenue - direct_cost
    customer_count = len(paid_customers)
    arpu = net_revenue // customer_count if customer_count else None
    cac = acquisition_cost // customer_count if customer_count else None
    ltv = None
    ltv_cac = None
    if monthly_churn_bps is not None and monthly_churn_bps > 0 and arpu is not None:
        ltv = arpu * 10000 // monthly_churn_bps
        if cac is not None and cac > 0:
            ltv_cac = ltv / cac

    return {
        "currency_code": currency,
        "period_start": start.isoformat(),
        "period_end": end.isoformat(),
        "event_scope": "caller_supplied_period_events",
        "payment_count": len(payments),
        "paying_customer_count": customer_count,
        "gross_collected_minor": paid_total,
        "refunds_minor": refund_total,
        "net_collected_minor": net_revenue,
        "direct_cost_minor": direct_cost,
        "contribution_after_direct_cost_minor": contribution,
        "acquisition_cost_minor": acquisition_cost,
        "arpu_minor": arpu,
        "blended_cac_minor": cac,
        "ltv_minor_estimate": ltv,
        "ltv_to_cac_ratio_estimate": ltv_cac,
        "customer_acquisition_cost_by_customer_minor": dict(sorted(customer_acquisition.items())),
        "profitability_status": "positive_contribution_before_overhead" if contribution > 0
            else "break_even_before_overhead" if contribution == 0
            else "negative_contribution",
        "excluded": ["taxes", "processor_fees", "fixed_overhead", "deferred_revenue",
                     "chargebacks", "unreconciled invoices", "unreported churn"],
        "notice": "Analytics only. Not audited revenue, accounting advice, a forecast, or a profit guarantee.",
    }
