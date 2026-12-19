from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation


@dataclass(frozen=True, slots=True)
class SettledPaymentEvent:
    event_id: str
    tenant_id: str
    order_id: str
    provider_reference: str
    amount: Decimal
    currency: str
    provider_verified: bool


@dataclass(frozen=True, slots=True)
class FinancePostingRequest:
    source_event_id: str
    tenant_id: str
    order_id: str
    provider_reference: str
    amount: Decimal
    currency: str


def to_posting_request(event: SettledPaymentEvent) -> FinancePostingRequest:
    if not event.provider_verified:
        raise PermissionError("Payment provider event is not verified")
    if not all((event.event_id, event.tenant_id, event.order_id, event.provider_reference)):
        raise ValueError("Payment event identifiers are required")
    try:
        amount = Decimal(event.amount)
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValueError("Invalid payment amount") from exc
    if not amount.is_finite() or amount <= 0:
        raise ValueError("Payment amount must be positive and finite")
    currency = event.currency.upper()
    if len(currency) != 3 or not currency.isalpha():
        raise ValueError("Currency must be a three-letter code")
    return FinancePostingRequest(event.event_id, event.tenant_id, event.order_id,
                                 event.provider_reference, amount, currency)
