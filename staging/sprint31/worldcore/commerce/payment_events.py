from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol


class PaymentStatus(StrEnum):
    PENDING = "pending"
    SETTLED = "settled"
    FAILED = "failed"
    REFUNDED = "refunded"


@dataclass(frozen=True, slots=True)
class VerifiedPaymentEvent:
    provider: str
    provider_event_id: str
    order_id: str
    tenant_id: str
    status: PaymentStatus
    signature_verified: bool


class PaymentEventStore(Protocol):
    def already_processed(self, provider: str, event_id: str) -> bool: ...
    def apply_once(self, event: VerifiedPaymentEvent) -> bool: ...


class PaymentEventProcessor:
    """Processes only events verified by a trusted provider adapter."""
    def __init__(self, store: PaymentEventStore):
        self.store = store

    def process(self, event: VerifiedPaymentEvent) -> bool:
        if not all((event.provider, event.provider_event_id,
                    event.order_id, event.tenant_id)):
            raise ValueError("Payment event identifiers are required")
        if not event.signature_verified:
            raise PermissionError("Unverified payment event")
        if self.store.already_processed(event.provider, event.provider_event_id):
            return False
        # The store must enforce a unique provider/event key and atomic update.
        return self.store.apply_once(event)
