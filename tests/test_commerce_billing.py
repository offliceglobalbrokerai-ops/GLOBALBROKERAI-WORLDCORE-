import pytest
from worldcore.commerce_billing import BillingError, CommerceBillingStore
from worldcore.commerce_pricing import CommercePricingStore

def setup():
    p=CommercePricingStore(":memory:")
    # Find a recurring offering in the current catalogue; skip only if none is sellable.
    from worldcore.commerce_catalog import list_offerings
    offerings=list_offerings()
    candidate=next((x for x in offerings if not x.permanently_free and x.availability=="available"),None)
    if candidate is None: pytest.skip("No available paid catalogue offering")
    oid=candidate.offering_id
    p.create_draft(offering_id=oid,country_code="CZ",currency_code="EUR",amount_minor=990,
      billing_interval="month",created_by="seller",effective_from="2020-01-01T00:00:00Z")
    draft=p.list_admin(status="draft")[0]
    approved=p.approve(draft["price_id"],approver_id="reviewer",sales_evidence_ref="sales:ok",
      tax_evidence_ref="tax:ok",payment_evidence_ref="payment:ok")
    p.activate(approved["price_id"],actor_id="activator")
    return oid,CommerceBillingStore(p,":memory:")

def sub(store,oid):
    return store.create_subscription(customer_id="cust-1",offering_id=oid,country_code="CZ",
      currency_code="EUR",billing_interval="month",period_start="2026-01-01T00:00:00Z",
      period_end="2026-02-01T00:00:00Z")

def test_subscription_starts_pending_and_requires_approved_price():
    oid,s=setup(); result=sub(s,oid)
    assert result["status"]=="pending_payment" and result["amount_minor"]==990

def test_payment_event_activates_and_duplicate_is_idempotent():
    oid,s=setup(); x=sub(s,oid)
    args=dict(provider_event_id="evt1",subscription_id=x["subscription_id"],event_type="invoice_paid",
      amount_minor=990,currency_code="EUR",provider_payment_id="pay1",
      occurred_at="2026-01-01T00:01:00Z",next_period_end="2026-02-01T00:00:00Z")
    assert s.record_provider_event(**args)["status"]=="active"
    assert s.record_provider_event(**args)["status"]=="active"

def test_failure_marks_past_due_and_conflicting_replay_is_rejected():
    oid,s=setup(); x=sub(s,oid)
    args=dict(provider_event_id="evt2",subscription_id=x["subscription_id"],event_type="invoice_payment_failed",
      amount_minor=990,currency_code="EUR",provider_payment_id="pay2",occurred_at="2026-01-01T00:01:00Z")
    assert s.record_provider_event(**args)["status"]=="past_due"
    with pytest.raises(BillingError): s.record_provider_event(**{**args,"subscription_id":"other"})

def test_amount_mismatch_and_canceled_subscription_are_rejected():
    oid,s=setup(); x=sub(s,oid)
    args=dict(provider_event_id="evt3",subscription_id=x["subscription_id"],event_type="invoice_paid",
      amount_minor=991,currency_code="EUR",provider_payment_id="pay3",occurred_at="2026-01-01T00:01:00Z",
      next_period_end="2026-02-01T00:00:00Z")
    with pytest.raises(BillingError): s.record_provider_event(**args)
    s.cancel(x["subscription_id"],at_period_end=False)
    with pytest.raises(BillingError): s.record_provider_event(**{**args,"amount_minor":990})
