from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum


class ListingStatus(StrEnum):
    DRAFT = "draft"
    REVIEW = "review"
    PUBLISHED = "published"
    SUSPENDED = "suspended"
    WITHDRAWN = "withdrawn"


@dataclass(frozen=True, slots=True)
class Listing:
    listing_id: str
    seller_tenant_id: str
    title: str
    currency: str
    price: Decimal
    status: ListingStatus = ListingStatus.DRAFT
    version: int = 1

    def __post_init__(self) -> None:
        if not self.listing_id or not self.seller_tenant_id or not self.title.strip():
            raise ValueError("Listing identifiers and title are required")
        if len(self.currency) != 3 or not self.currency.isalpha() or not self.currency.isupper():
            raise ValueError("Currency must be a three-letter uppercase code")
        if not self.price.is_finite() or self.price < Decimal("0"):
            raise ValueError("Price must be finite and non-negative")
        if self.version < 1:
            raise ValueError("Version must be positive")


_ALLOWED = {
    ListingStatus.DRAFT: {ListingStatus.REVIEW, ListingStatus.WITHDRAWN},
    ListingStatus.REVIEW: {ListingStatus.PUBLISHED, ListingStatus.DRAFT, ListingStatus.SUSPENDED},
    ListingStatus.PUBLISHED: {ListingStatus.SUSPENDED, ListingStatus.WITHDRAWN},
    ListingStatus.SUSPENDED: {ListingStatus.REVIEW, ListingStatus.WITHDRAWN},
    ListingStatus.WITHDRAWN: set(),
}


def transition_listing(listing: Listing, target: ListingStatus) -> Listing:
    if target not in _ALLOWED[listing.status]:
        raise ValueError("Invalid listing status transition")
    return Listing(listing.listing_id, listing.seller_tenant_id,
                   listing.title, listing.currency, listing.price,
                   target, listing.version + 1)
