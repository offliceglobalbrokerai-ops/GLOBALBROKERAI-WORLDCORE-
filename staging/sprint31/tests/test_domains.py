from decimal import Decimal
from datetime import date
import pytest

from staging.sprint31.worldcore.business.workflow import (
    BusinessRecord, BusinessStage, BusinessWorkflow,
)
from staging.sprint31.worldcore.commerce.payment_events import (
    PaymentEventProcessor, PaymentStatus, VerifiedPaymentEvent,
)
from staging.sprint31.worldcore.marketplace.catalog import (
    Listing, ListingStatus, transition_listing,
)
from staging.sprint31.worldcore.regional.profiles import CountryProfile, RegionalRule
from staging.sprint31.worldcore.education.progress import (
    LearningProgressService, EnrollmentStatus,
)
from staging.sprint31.worldcore.creator.publishing import (
    CreatorAsset, PublishingService, PublicationStatus,
)
from staging.sprint31.worldcore.developer.webhooks import sign_payload, verify_signature
from staging.sprint31.worldcore.integration.finance_events import (
    SettledPaymentEvent, to_posting_request,
)


class MemoryBusinessRepo:
    def __init__(self, record): self.record = record
    def get(self, tenant_id, record_id):
        if self.record.tenant_id != tenant_id or self.record.record_id != record_id:
            return None
        return self.record
    def save(self, record, *, expected_version):
        assert self.record.version == expected_version
        self.record = record


class MemoryPaymentStore:
    def __init__(self): self.events = set(); self.applied = []
    def already_processed(self, provider, event_id):
        return (provider, event_id) in self.events
    def apply_once(self, event):
        key = (event.provider, event.provider_event_id)
        if key in self.events: return False
        self.events.add(key); self.applied.append(event); return True


def test_business_workflow_requires_approval_and_version():
    repo = MemoryBusinessRepo(BusinessRecord("r1", "t1", BusinessStage.APPROVED))
    workflow = BusinessWorkflow(repo)
    with pytest.raises(PermissionError):
        workflow.transition(tenant_id="t1", record_id="r1",
                            target=BusinessStage.CONTRACTED, expected_version=1)
    result = workflow.transition(tenant_id="t1", record_id="r1",
                                 target=BusinessStage.CONTRACTED,
                                 expected_version=1, approval_verified=True)
    assert result.version == 2


def test_payment_event_requires_verification_and_is_idempotent():
    store = MemoryPaymentStore()
    processor = PaymentEventProcessor(store)
    event = VerifiedPaymentEvent("provider-x", "evt-1", "o1", "t1",
                                 PaymentStatus.SETTLED, True)
    assert processor.process(event) is True
    assert processor.process(event) is False


def test_marketplace_listing_lifecycle_and_price_validation():
    listing = Listing("l1", "seller-t1", "Digital course", "EUR", Decimal("19.90"))
    listing = transition_listing(listing, ListingStatus.REVIEW)
    listing = transition_listing(listing, ListingStatus.PUBLISHED)
    assert listing.version == 3
    with pytest.raises(ValueError):
        Listing("bad", "seller", "Item", "EUR", Decimal("-1"))


def test_regional_profile_rejects_foreign_country_rule():
    rule = RegionalRule("r1", "SK", "tax", "official-source", date(2026, 1, 1),
                        "reviewer", "verified")
    with pytest.raises(ValueError):
        CountryProfile("CZ", "cs-CZ", "CZK", "Europe/Prague", ("cs",), (rule,))


def test_education_progress_completes_required_lessons():
    service = LearningProgressService()
    progress = service.record_lesson("u1", "c1", "l1", {"l1", "l2"})
    assert progress.status == EnrollmentStatus.ACTIVE
    progress = service.record_lesson("u1", "c1", "l2", {"l1", "l2"})
    assert progress.status == EnrollmentStatus.COMPLETED


def test_creator_requires_review_before_publish():
    service = PublishingService()
    service.create(CreatorAsset("a1", "owner", "t1", "Title"))
    with pytest.raises(ValueError):
        service.publish("a1", "t1")
    service.submit_for_review("a1", "t1", "review-1")
    service.decide_review("a1", "t1", approved=True, reviewer_id="reviewer")
    assert service.publish("a1", "t1").status == PublicationStatus.PUBLISHED


def test_webhook_signature_detects_tampering():
    secret = b"s" * 32
    payload = {"event": "payment.settled", "amount": "10.00"}
    signature = sign_payload(secret, payload)
    assert verify_signature(secret, payload, signature)
    assert not verify_signature(secret, {**payload, "amount": "11.00"}, signature)


def test_finance_rejects_unverified_provider_event():
    event = SettledPaymentEvent("e1", "t1", "o1", "p1",
                                Decimal("12.50"), "EUR", False)
    with pytest.raises(PermissionError):
        to_posting_request(event)
