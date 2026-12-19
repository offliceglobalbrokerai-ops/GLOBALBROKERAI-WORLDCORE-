from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol


class BusinessStage(StrEnum):
    LEAD = "lead"
    QUALIFIED = "qualified"
    PROPOSAL = "proposal"
    APPROVED = "approved"
    CONTRACTED = "contracted"
    DELIVERY = "delivery"
    COMPLETED = "completed"
    LOST = "lost"


@dataclass(frozen=True, slots=True)
class BusinessRecord:
    record_id: str
    tenant_id: str
    stage: BusinessStage
    version: int = 1


class BusinessRepository(Protocol):
    def get(self, tenant_id: str, record_id: str) -> BusinessRecord | None: ...
    def save(self, record: BusinessRecord, *, expected_version: int) -> None: ...


class BusinessWorkflow:
    _TRANSITIONS = {
        BusinessStage.LEAD: {BusinessStage.QUALIFIED, BusinessStage.LOST},
        BusinessStage.QUALIFIED: {BusinessStage.PROPOSAL, BusinessStage.LOST},
        BusinessStage.PROPOSAL: {BusinessStage.APPROVED, BusinessStage.LOST},
        BusinessStage.APPROVED: {BusinessStage.CONTRACTED},
        BusinessStage.CONTRACTED: {BusinessStage.DELIVERY},
        BusinessStage.DELIVERY: {BusinessStage.COMPLETED},
        BusinessStage.COMPLETED: set(),
        BusinessStage.LOST: set(),
    }

    def __init__(self, repository: BusinessRepository):
        self.repository = repository

    def transition(self, *, tenant_id: str, record_id: str,
                   target: BusinessStage, expected_version: int,
                   approval_verified: bool = False) -> BusinessRecord:
        if not tenant_id or not record_id:
            raise ValueError("Tenant and record identifiers are required")
        current = self.repository.get(tenant_id, record_id)
        if current is None:
            raise LookupError("Business record not found")
        if current.tenant_id != tenant_id:
            raise PermissionError("Tenant boundary violation")
        if current.version != expected_version:
            raise RuntimeError("Concurrent modification detected")
        if target not in self._TRANSITIONS[current.stage]:
            raise ValueError("Invalid business stage transition")
        if target == BusinessStage.CONTRACTED and not approval_verified:
            raise PermissionError("Verified approval is required")
        updated = BusinessRecord(current.record_id, current.tenant_id,
                                 target, current.version + 1)
        self.repository.save(updated, expected_version=current.version)
        return updated
