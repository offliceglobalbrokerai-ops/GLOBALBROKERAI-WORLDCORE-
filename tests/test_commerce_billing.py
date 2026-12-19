import pytest
from worldcore.commerce_billing import BillingError, CommerceBillingStore

class FakePricing:
    def get_active(self, **kwargs):
        if kwargs["offering_id"] != "paid.example" or kwargs["currency_code"] != "EUR":
            return None
        return {"price_id":"price-1","amount_minor":990,"billing_interval":"month"}

def setup():
    return CommerceBillingStore(FakePricing(),":memory:")

def sub(store):
    return store.create_subscription(customer_id="cust-1",offering_id="paid.example",
      country_code="CZ",currency_code="EUR",billing_interval="month",
      period_start="2026-01-01T00:00:00Z",period_end="2026-02-01T00:00:00Z")

def test_subscription_starts_pending_and_requires_approved_recurring_price():
    s=setup(); result=sub(s)
    assert result["status"]=="pending_payment" and result["amount_minor"]==990
    with pytest.raises(BillingError):
        s.create_subscription(customer_id="cust",offering_id="not-sellable",country_code="CZ",
          currency_code="EUR",billing_interval="month",period_start="2026-01-01T00:00:00Z",
          period_end="2026-02-01T00:00:00Z")

def test_payment_event_activates_and_duplicate_is_idempotent():
    s=setup(); x=sub(s)
    args=dict(provider_event_id="evt1",subscription_id=x["subscription_id"],event_type="invoice_paid",
      amount_minor=990,currency_code="EUR",provider_payment_id="pay1",
      occurred_at="2026-01-01T00:01:00Z",next_period_end="2026-02-01T00:00:00Z")
    assert s.record_provider_event(**args)["status"]=="active"
    assert s.record_provider_event(**args)["status"]=="active"

def test_failure_marks_past_due_and_conflicting_replay_is_rejected():
    s=setup(); x=sub(s)
    args=dict(provider_event_id="evt2",subscription_id=x["subscription_id"],event_type="invoice_payment_failed",
      amount_minor=990,currency_code="EUR",provider_payment_id="pay2",occurred_at="2026-01-01T00:01:00Z")
    assert s.record_provider_event(**args)["status"]=="past_due"
    with pytest.raises(BillingError): s.record_provider_event(**{**args,"subscription_id":"other"})
    with pytest.raises(BillingError): s.record_provider_event(**{**args,"amount_minor":991})

def test_amount_mismatch_and_canceled_subscription_are_rejected():
    s=setup(); x=sub(s)
    args=dict(provider_event_id="evt3",subscription_id=x["subscription_id"],event_type="invoice_paid",
      amount_minor=991,currency_code="EUR",provider_payment_id="pay3",occurred_at="2026-01-01T00:01:00Z",
      next_period_end="2026-02-01T00:00:00Z")
    with pytest.raises(BillingError): s.record_provider_event(**args)
    s.cancel(x["subscription_id"],at_period_end=False)
    with pytest.raises(BillingError): s.record_provider_event(**{**args,"amount_minor":990})
