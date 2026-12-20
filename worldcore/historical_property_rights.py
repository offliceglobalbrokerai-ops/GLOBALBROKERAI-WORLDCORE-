"""Structured register for historical property, ownership and church-asset evidence.

This module stores claims and source provenance; it does not decide legal title.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Optional


OWNERSHIP_ROLES = {
    "owner", "co_owner", "tenant", "beneficiary", "heir", "trustee",
    "lord", "institutional_holder", "state_custodian", "claimant",
}
EVENT_TYPES = {
    "acquisition", "sale", "gift", "inheritance", "dowry", "pledge",
    "mortgage", "lease", "confiscation", "restitution", "seizure",
    "boundary_change", "division", "merger", "donation", "unknown",
}
DISPUTE_TYPES = {
    "ownership", "inheritance", "debt", "mortgage", "boundary",
    "easement", "rent", "confiscation", "restitution", "church_property",
    "patronage", "tithe", "monastery_endowment", "other",
}
EVIDENCE_STATES = {
    "original_inspected", "certified_copy", "archival_description",
    "published_edition", "transcript", "ocr_only", "secondary_reference",
    "unverified",
}
CLAIM_STATES = {
    "documented", "court_found", "alleged", "disputed", "uncertain",
    "rejected", "superseded",
}


@dataclass(frozen=True)
class PropertyAsset:
    asset_id: str
    asset_type: str
    historical_name: str
    place_name: str
    jurisdiction: str
    description: str = ""
    modern_location_note: str = ""
    geometry_ref: Optional[str] = None

    def validate(self) -> None:
        for name in ("asset_id", "asset_type", "historical_name", "place_name", "jurisdiction"):
            if not getattr(self, name).strip():
                raise ValueError(f"{name} is required")


@dataclass(frozen=True)
class OwnershipEvent:
    event_id: str
    asset_id: str
    event_type: str
    event_date_from: Optional[date]
    event_date_to: Optional[date]
    actor_id: str
    role: str
    counterparty_id: Optional[str] = None
    consideration: Optional[str] = None
    claim_state: str = "documented"
    evidence_ids: tuple[str, ...] = ()

    def validate(self) -> None:
        if not self.event_id.strip() or not self.asset_id.strip() or not self.actor_id.strip():
            raise ValueError("event_id, asset_id and actor_id are required")
        if self.event_type not in EVENT_TYPES:
            raise ValueError("unsupported ownership event type")
        if self.role not in OWNERSHIP_ROLES:
            raise ValueError("unsupported ownership role")
        if self.claim_state not in CLAIM_STATES:
            raise ValueError("unsupported claim state")
        if self.event_date_from and self.event_date_to and self.event_date_to < self.event_date_from:
            raise ValueError("event date range is reversed")


@dataclass(frozen=True)
class PropertyDispute:
    dispute_id: str
    asset_id: str
    dispute_type: str
    court_id: Optional[str]
    case_reference: Optional[str]
    parties: tuple[str, ...]
    filed_date: Optional[date] = None
    decision_date: Optional[date] = None
    outcome_summary: str = ""
    outcome_state: str = "uncertain"
    evidence_ids: tuple[str, ...] = ()

    def validate(self) -> None:
        if not self.dispute_id.strip() or not self.asset_id.strip():
            raise ValueError("dispute_id and asset_id are required")
        if self.dispute_type not in DISPUTE_TYPES:
            raise ValueError("unsupported property dispute type")
        if self.outcome_state not in CLAIM_STATES:
            raise ValueError("unsupported outcome state")
        if self.filed_date and self.decision_date and self.decision_date < self.filed_date:
            raise ValueError("decision date precedes filing date")


@dataclass(frozen=True)
class PropertyEvidence:
    evidence_id: str
    source_title: str
    repository_name: str
    fond: str = ""
    inventory_number: str = ""
    box_or_book: str = ""
    folio_or_page: str = ""
    digital_url: Optional[str] = None
    image_ids: tuple[str, ...] = ()
    evidence_state: str = "unverified"
    rights_status: str = "unknown"
    citation_text: str = ""

    def validate(self) -> None:
        if not self.evidence_id.strip() or not self.source_title.strip():
            raise ValueError("evidence_id and source_title are required")
        if self.evidence_state not in EVIDENCE_STATES:
            raise ValueError("unsupported evidence state")
        if self.rights_status not in {"unknown", "public_domain", "licensed", "permission_required", "restricted"}:
            raise ValueError("unsupported rights status")


@dataclass
class HistoricalPropertyRegister:
    assets: dict[str, PropertyAsset] = field(default_factory=dict)
    ownership_events: dict[str, OwnershipEvent] = field(default_factory=dict)
    disputes: dict[str, PropertyDispute] = field(default_factory=dict)
    evidence: dict[str, PropertyEvidence] = field(default_factory=dict)

    def add_asset(self, item: PropertyAsset) -> None:
        item.validate()
        if item.asset_id in self.assets:
            raise ValueError("duplicate asset_id")
        self.assets[item.asset_id] = item

    def add_evidence(self, item: PropertyEvidence) -> None:
        item.validate()
        if item.evidence_id in self.evidence:
            raise ValueError("duplicate evidence_id")
        self.evidence[item.evidence_id] = item

    def add_ownership_event(self, item: OwnershipEvent) -> None:
        item.validate()
        if item.asset_id not in self.assets:
            raise ValueError("unknown asset_id")
        if item.event_id in self.ownership_events:
            raise ValueError("duplicate event_id")
        self._require_evidence(item.evidence_ids)
        self.ownership_events[item.event_id] = item

    def add_dispute(self, item: PropertyDispute) -> None:
        item.validate()
        if item.asset_id not in self.assets:
            raise ValueError("unknown asset_id")
        if item.dispute_id in self.disputes:
            raise ValueError("duplicate dispute_id")
        self._require_evidence(item.evidence_ids)
        self.disputes[item.dispute_id] = item

    def _require_evidence(self, evidence_ids: tuple[str, ...]) -> None:
        missing = [key for key in evidence_ids if key not in self.evidence]
        if missing:
            raise ValueError(f"unknown evidence ids: {', '.join(missing)}")

    def events_for_asset(self, asset_id: str) -> list[OwnershipEvent]:
        if asset_id not in self.assets:
            raise KeyError(asset_id)
        return sorted(
            (event for event in self.ownership_events.values() if event.asset_id == asset_id),
            key=lambda event: event.event_date_from or date.min,
        )

    def disputes_for_asset(self, asset_id: str) -> list[PropertyDispute]:
        if asset_id not in self.assets:
            raise KeyError(asset_id)
        return sorted(
            (case for case in self.disputes.values() if case.asset_id == asset_id),
            key=lambda case: case.filed_date or date.min,
        )
