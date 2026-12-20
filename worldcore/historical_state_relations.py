"""Historical register of states, treaties, territory, public debt and courts.

This is an evidence register, not a legal opinion on present-day sovereignty,
state succession, treaty validity or responsibility.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Optional


TREATY_TYPES = {
    "peace", "alliance", "border", "trade", "maritime", "tribute",
    "loan", "reparations", "capitulation", "succession", "union",
    "separation", "ceasefire", "extradition", "other",
}
TREATY_STATES = {
    "draft", "signed", "ratified", "in_force", "expired", "terminated",
    "superseded", "contested", "unknown",
}
TERRITORY_EVENT_TYPES = {
    "cession", "annexation", "independence", "union", "dissolution",
    "partition", "occupation", "administration_transfer", "border_delimitation",
    "border_demarcation", "plebiscite", "arbitration", "judgment",
    "restoration", "other",
}
PROCEEDING_TYPES = {
    "interstate", "territorial", "boundary", "treaty_interpretation",
    "state_responsibility", "reparations", "succession", "debt",
    "diplomatic_protection", "other",
}
SOURCE_STATES = {
    "original_inspected", "official_publication", "certified_copy",
    "archival_catalogue", "published_edition", "secondary_source",
    "transcript", "unverified",
}


@dataclass(frozen=True)
class HistoricalState:
    state_id: str
    historical_name: str
    state_type: str
    valid_from: Optional[date] = None
    valid_to: Optional[date] = None
    predecessor_ids: tuple[str, ...] = ()
    successor_ids: tuple[str, ...] = ()
    note: str = ""

    def validate(self) -> None:
        if not self.state_id.strip() or not self.historical_name.strip() or not self.state_type.strip():
            raise ValueError("state identity fields are required")
        if self.valid_from and self.valid_to and self.valid_to < self.valid_from:
            raise ValueError("state validity range is reversed")


@dataclass(frozen=True)
class StateSource:
    source_id: str
    title: str
    repository_or_publisher: str
    source_state: str
    citation: str = ""
    url: Optional[str] = None
    archival_reference: Optional[str] = None
    rights_status: str = "unknown"

    def validate(self) -> None:
        if not self.source_id.strip() or not self.title.strip() or not self.repository_or_publisher.strip():
            raise ValueError("source identity fields are required")
        if self.source_state not in SOURCE_STATES:
            raise ValueError("unsupported source state")
        if self.rights_status not in {"unknown", "public_domain", "licensed", "permission_required", "restricted"}:
            raise ValueError("unsupported rights status")


@dataclass(frozen=True)
class StateTreaty:
    treaty_id: str
    title: str
    treaty_type: str
    parties: tuple[str, ...]
    signed_date: Optional[date]
    effective_date: Optional[date]
    end_date: Optional[date] = None
    status: str = "unknown"
    territory_ids: tuple[str, ...] = ()
    obligations_summary: str = ""
    clauses: tuple[str, ...] = ()
    source_ids: tuple[str, ...] = ()

    def validate(self) -> None:
        if not self.treaty_id.strip() or not self.title.strip():
            raise ValueError("treaty identity fields are required")
        if self.treaty_type not in TREATY_TYPES:
            raise ValueError("unsupported treaty type")
        if len(set(self.parties)) < 2:
            raise ValueError("a treaty requires at least two distinct parties")
        if self.status not in TREATY_STATES:
            raise ValueError("unsupported treaty status")
        if self.signed_date and self.effective_date and self.effective_date < self.signed_date:
            raise ValueError("effective date precedes signature date")
        if self.effective_date and self.end_date and self.end_date < self.effective_date:
            raise ValueError("treaty end date precedes effective date")
        if not self.source_ids:
            raise ValueError("treaty requires at least one source")


@dataclass(frozen=True)
class Territory:
    territory_id: str
    historical_name: str
    territory_type: str
    region_note: str = ""
    modern_geography_ref: Optional[str] = None

    def validate(self) -> None:
        if not self.territory_id.strip() or not self.historical_name.strip() or not self.territory_type.strip():
            raise ValueError("territory identity fields are required")


@dataclass(frozen=True)
class TerritoryEvent:
    event_id: str
    territory_id: str
    event_type: str
    event_date: Optional[date]
    from_state_id: Optional[str]
    to_state_id: Optional[str]
    legal_basis_ids: tuple[str, ...]
    source_ids: tuple[str, ...]
    control_note: str = ""
    recognition_note: str = ""

    def validate(self) -> None:
        if not self.event_id.strip() or not self.territory_id.strip():
            raise ValueError("territory event identity fields are required")
        if self.event_type not in TERRITORY_EVENT_TYPES:
            raise ValueError("unsupported territory event type")
        if not self.source_ids:
            raise ValueError("territory event requires sources")
        if self.from_state_id and self.to_state_id and self.from_state_id == self.to_state_id:
            raise ValueError("territory transfer parties must differ")


@dataclass(frozen=True)
class StateDebt:
    debt_id: str
    debtor_state_id: str
    creditor_id: str
    debt_type: str
    principal_amount: Optional[str]
    currency: Optional[str]
    obligation_date: Optional[date]
    maturity_date: Optional[date]
    status: str
    treaty_id: Optional[str] = None
    successor_state_id: Optional[str] = None
    source_ids: tuple[str, ...] = ()
    amount_note: str = ""

    def validate(self) -> None:
        if not self.debt_id.strip() or not self.debtor_state_id.strip() or not self.creditor_id.strip():
            raise ValueError("debt identity fields are required")
        if not self.debt_type.strip() or not self.status.strip():
            raise ValueError("debt type and status are required")
        if self.obligation_date and self.maturity_date and self.maturity_date < self.obligation_date:
            raise ValueError("debt maturity precedes obligation date")
        if self.principal_amount is not None and not self.currency:
            raise ValueError("a stated amount requires a currency")
        if not self.source_ids:
            raise ValueError("state debt requires at least one source")


@dataclass(frozen=True)
class StateProceeding:
    proceeding_id: str
    proceeding_type: str
    parties: tuple[str, ...]
    forum_name: str
    case_reference: Optional[str]
    filed_date: Optional[date]
    decision_date: Optional[date]
    outcome_status: str
    outcome_summary: str = ""
    territory_ids: tuple[str, ...] = ()
    treaty_ids: tuple[str, ...] = ()
    source_ids: tuple[str, ...] = ()

    def validate(self) -> None:
        if not self.proceeding_id.strip() or not self.forum_name.strip():
            raise ValueError("proceeding identity fields are required")
        if self.proceeding_type not in PROCEEDING_TYPES:
            raise ValueError("unsupported proceeding type")
        if len(set(self.parties)) < 2:
            raise ValueError("proceeding requires at least two distinct parties")
        if self.filed_date and self.decision_date and self.decision_date < self.filed_date:
            raise ValueError("decision date precedes filing date")
        if not self.source_ids:
            raise ValueError("proceeding requires at least one source")


@dataclass
class HistoricalStateRelations:
    states: dict[str, HistoricalState] = field(default_factory=dict)
    sources: dict[str, StateSource] = field(default_factory=dict)
    treaties: dict[str, StateTreaty] = field(default_factory=dict)
    territories: dict[str, Territory] = field(default_factory=dict)
    territory_events: dict[str, TerritoryEvent] = field(default_factory=dict)
    debts: dict[str, StateDebt] = field(default_factory=dict)
    proceedings: dict[str, StateProceeding] = field(default_factory=dict)

    def _add_unique(self, collection: dict, key: str, item: object) -> None:
        if key in collection:
            raise ValueError(f"duplicate identifier: {key}")
        collection[key] = item

    def add_state(self, item: HistoricalState) -> None:
        item.validate()
        self._add_unique(self.states, item.state_id, item)

    def add_source(self, item: StateSource) -> None:
        item.validate()
        self._add_unique(self.sources, item.source_id, item)

    def _require_sources(self, source_ids: tuple[str, ...]) -> None:
        missing = [key for key in source_ids if key not in self.sources]
        if missing:
            raise ValueError(f"unknown source ids: {', '.join(missing)}")

    def add_treaty(self, item: StateTreaty) -> None:
        item.validate()
        if any(party not in self.states for party in item.parties):
            raise ValueError("treaty references an unknown state")
        if any(territory not in self.territories for territory in item.territory_ids):
            raise ValueError("treaty references an unknown territory")
        self._require_sources(item.source_ids)
        self._add_unique(self.treaties, item.treaty_id, item)

    def add_territory(self, item: Territory) -> None:
        item.validate()
        self._add_unique(self.territories, item.territory_id, item)

    def add_territory_event(self, item: TerritoryEvent) -> None:
        item.validate()
        if item.territory_id not in self.territories:
            raise ValueError("unknown territory")
        for state_id in (item.from_state_id, item.to_state_id):
            if state_id and state_id not in self.states:
                raise ValueError(f"unknown state: {state_id}")
        if any(key not in self.treaties for key in item.legal_basis_ids):
            raise ValueError("unknown treaty legal basis")
        self._require_sources(item.source_ids)
        self._add_unique(self.territory_events, item.event_id, item)

    def add_debt(self, item: StateDebt) -> None:
        item.validate()
        if item.debtor_state_id not in self.states:
            raise ValueError("unknown debtor state")
        if item.successor_state_id and item.successor_state_id not in self.states:
            raise ValueError("unknown successor state")
        if item.treaty_id and item.treaty_id not in self.treaties:
            raise ValueError("unknown treaty")
        self._require_sources(item.source_ids)
        self._add_unique(self.debts, item.debt_id, item)

    def add_proceeding(self, item: StateProceeding) -> None:
        item.validate()
        if any(party not in self.states for party in item.parties):
            raise ValueError("proceeding references an unknown state party")
        if any(key not in self.territories for key in item.territory_ids):
            raise ValueError("proceeding references an unknown territory")
        if any(key not in self.treaties for key in item.treaty_ids):
            raise ValueError("proceeding references an unknown treaty")
        self._require_sources(item.source_ids)
        self._add_unique(self.proceedings, item.proceeding_id, item)

    def events_for_territory(self, territory_id: str) -> list[TerritoryEvent]:
        if territory_id not in self.territories:
            raise KeyError(territory_id)
        return sorted(
            (event for event in self.territory_events.values() if event.territory_id == territory_id),
            key=lambda event: (event.event_date or date.min, event.event_id),
        )

    def debts_of_state(self, state_id: str) -> list[StateDebt]:
        if state_id not in self.states:
            raise KeyError(state_id)
        return sorted(
            (debt for debt in self.debts.values() if debt.debtor_state_id == state_id),
            key=lambda debt: (debt.obligation_date or date.min, debt.debt_id),
        )
