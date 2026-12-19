from decimal import Decimal

import pytest

from staging.sprint31.worldcore.business.workflow import (
    BusinessRecord,
    BusinessStage,
    BusinessWorkflow,
)
from staging.sprint31.worldcore.commerce.payment_events import (
    PaymentEventProcessor,
    PaymentStatus,
    VerifiedPaymentEvent,
)
from staging.sprint31.worldcore.marketplace.catalog import (
    Listing,
    ListingStatus,
    transition_listing,
)


class Repo:
    def __init__(self, record):
        self.record = record

    def get(self, tenant_id, record_id):
        if self.record.tenant_id != tenant_id or self.record.record_id != record_id:
            return None
        return self.record

    def save(self, record, *, expected_version):
        if self.record.version != expected_version:
            raise RuntimeError("stale version")
        self.record = record


class Store:
    def already_processed(self, provider, event_id):
        return False

    def apply_once(self, event):
        return True


def test_business_workflow_does_not_disclose_other_tenant_record():
    workflow = BusinessWorkflow(
        Repo(BusinessRecord("r-1", "tenant-a", BusinessStage.LEAD))
    )
    with pytest.raises(LookupError):
        workflow.transition(
            tenant_id="tenant-b",
            record_id="r-1",
            target=BusinessStage.QUALIFIED,
            expected_version=1,
        )


def test_business_workflow_rejects_invalid_stage_jump():
    workflow = BusinessWorkflow(
        Repo(BusinessRecord("r-1", "tenant-a", BusinessStage.LEAD))
    )
    with pytest.raises(ValueError, match="Invalid"):
        workflow.transition(
            tenant_id="tenant-a",
            record_id="r-1",
            target=BusinessStage.COMPLETED,
            expected_version=1,
        )


def test_unverified_payment_event_is_rejected():
    processor = PaymentEventProcessor(Store())
    event = VerifiedPaymentEvent(
        "provider", "event-1", "order-1", "tenant-a",
        PaymentStatus.SETTLED, False,
    )
    with pytest.raises(PermissionError):
        processor.process(event)


def test_marketplace_withdrawn_listing_cannot_be_republished():
    listing = Listing(
        "listing-1", "tenant-a", "Title", "EUR", Decimal("5.00")
    )
    withdrawn = transition_listing(listing, ListingStatus.WITHDRAWN)
    with pytest.raises(ValueError):
        transition_listing(withdrawn, ListingStatus.REVIEW)
