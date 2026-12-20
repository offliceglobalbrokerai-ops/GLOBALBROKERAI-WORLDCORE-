"""Offline EU-Asia B2B matchmaking and licensed-data intake workflow.

No network, transfer, payment, scraping, or automatic legal approval.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from hashlib import sha256
from typing import Callable

class Status(str, Enum):
    DRAFT = "draft"
    REVIEW = "review"
    APPROVED = "approved"
    BLOCKED = "blocked"
    COMPLETED = "completed"

class BridgeError(ValueError):
    pass

@dataclass(frozen=True)
class Review:
    identity_verified: bool = False
    partner_verified: bool = False
    lawful_basis_reviewed: bool = False
    data_rights_verified: bool = False
    transfer_mechanism_approved: bool = False
    sanctions_review_passed: bool = False
    export_controls_passed: bool = False
    human_approved: bool = False

@dataclass
class Case:
    case_id: str
    tenant_id: str
    origin_country: str
    destination_country: str
    purpose: str
    category: str  # trade or training_data
    dataset_contains_personal_data: bool = False
    status: Status = Status.DRAFT
    review: Review = field(default_factory=Review)
    events: list[dict[str, str]] = field(default_factory=list)
    processed_keys: set[str] = field(default_factory=set)

    def __post_init__(self):
        if not self.case_id or not self.tenant_id or not self.purpose.strip():
            raise BridgeError("case, tenant and purpose are required")
        if self.category not in {"trade", "training_data"}:
            raise BridgeError("unsupported category")
        for code in (self.origin_country, self.destination_country):
            if len(code) != 2 or not code.isascii() or not code.isalpha() or code != code.upper():
                raise BridgeError("country must be uppercase two-letter code")
        self._record("created")

    def _record(self, event: str) -> None:
        self.events.append({"at": datetime.now(timezone.utc).isoformat(), "event": event})

    def submit(self, key: str) -> Status:
        if not key:
            raise BridgeError("idempotency key required")
        if key in self.processed_keys:
            return self.status
        if self.status != Status.DRAFT:
            raise BridgeError("case not in draft")
        self.status = Status.REVIEW
        self.processed_keys.add(key)
        self._record("submitted_for_review")
        return self.status

    def decide(self, review: Review, key: str) -> Status:
        if not key:
            raise BridgeError("idempotency key required")
        if key in self.processed_keys:
            return self.status
        if self.status != Status.REVIEW:
            raise BridgeError("case not awaiting review")
        self.review = review
        required = [review.identity_verified, review.partner_verified, review.lawful_basis_reviewed,
                    review.sanctions_review_passed, review.export_controls_passed, review.human_approved]
        if self.category == "training_data":
            required.append(review.data_rights_verified)
        if self.dataset_contains_personal_data:
            required.append(review.transfer_mechanism_approved)
        self.status = Status.APPROVED if all(required) else Status.BLOCKED
        self.processed_keys.add(key)
        self._record("approved" if self.status == Status.APPROVED else "blocked_missing_approval")
        return self.status

    def complete(self, key: str) -> Status:
        if not key:
            raise BridgeError("idempotency key required")
        if key in self.processed_keys:
            return self.status
        if self.status != Status.APPROVED:
            raise BridgeError("case not approved")
        self.status = Status.COMPLETED
        self.processed_keys.add(key)
        self._record("completed_offline_no_data_transfer")
        return self.status


def request_fingerprint(tenant_id: str, request_id: str) -> str:
    if not tenant_id or not request_id:
        raise BridgeError("tenant and request IDs required")
    return sha256(f"{len(tenant_id)}:{tenant_id}:{request_id}".encode()).hexdigest()

class CircuitBreaker:
    """Local state machine for future adapters; never executes a remote request itself."""
    def __init__(self, threshold: int = 3):
        if threshold < 1:
            raise BridgeError("threshold must be positive")
        self.threshold = threshold
        self.failures = 0
        self.open = False

    def call(self, operation: Callable[[], object]) -> object:
        if self.open:
            raise BridgeError("provider circuit open")
        try:
            result = operation()
        except Exception:
            self.failures += 1
            if self.failures >= self.threshold:
                self.open = True
            raise
        self.failures = 0
        return result

    def reset_by_operator(self) -> None:
        self.failures = 0
        self.open = False
