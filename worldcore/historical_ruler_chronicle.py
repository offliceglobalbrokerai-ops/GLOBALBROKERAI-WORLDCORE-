"""Evidence-based chronicle of rulers, decisions and jurisdictional change."""
from __future__ import annotations
from dataclasses import dataclass, field
from datetime import date
from typing import Optional

EVENT_TYPES = {
    "accession", "abdication", "marriage", "inheritance", "purchase",
    "sale", "grant", "donation", "conquest", "withdrawal", "treaty",
    "war", "battle", "siege", "border_change", "court_decision",
    "law_enactment", "tax_change", "debt", "confiscation", "restitution",
    "jurisdiction_change", "administrative_reform", "religious_policy",
    "diplomatic_mission", "succession", "other",
}
CLAIM_TYPES = {"documented_fact", "contemporary_claim", "later_interpretation", "disputed"}
SOURCE_TYPES = {
    "original_charter", "official_record", "court_record", "treaty_text",
    "chronicle", "map", "account_book", "archaeology", "published_edition",
    "scholarly_work", "other",
}


@dataclass(frozen=True)
class HistoricalActor:
    actor_id: str
    display_name: str
    actor_type: str
    dynasty_or_house: Optional[str] = None
    valid_from: Optional[date] = None
    valid_to: Optional[date] = None
    note: str = ""

    def validate(self):
        if not self.actor_id.strip() or not self.display_name.strip() or not self.actor_type.strip():
            raise ValueError("actor identity fields are required")
        if self.valid_from and self.valid_to and self.valid_to < self.valid_from:
            raise ValueError("actor date range is reversed")


@dataclass(frozen=True)
class ChronicleSource:
    source_id: str
    title: str
    source_type: str
    repository_or_publisher: str
    reference: str = ""
    url: Optional[str] = None
    inspected_state: str = "unverified"
    rights_status: str = "unknown"

    def validate(self):
        if not self.source_id.strip() or not self.title.strip() or not self.repository_or_publisher.strip():
            raise ValueError("source identity fields are required")
        if self.source_type not in SOURCE_TYPES:
            raise ValueError("unsupported source type")
        if self.rights_status not in {"unknown", "public_domain", "licensed", "permission_required", "restricted"}:
            raise ValueError("unsupported rights status")


@dataclass(frozen=True)
class HistoricalDecisionEvent:
    event_id: str
    title: str
    event_type: str
    date_from: Optional[date]
    date_to: Optional[date]
    place: str
    actors: tuple[str, ...]
    affected_territories: tuple[str, ...]
    jurisdiction_before: Optional[str]
    jurisdiction_after: Optional[str]
    claim_type: str
    explanation: str
    consequences: tuple[str, ...]
    source_ids: tuple[str, ...]
    linked_treaty_ids: tuple[str, ...] = ()
    linked_case_ids: tuple[str, ...] = ()
    linked_property_ids: tuple[str, ...] = ""

    def validate(self):
        if not self.event_id.strip() or not self.title.strip() or not self.place.strip():
            raise ValueError("event identity and place are required")
        if self.event_type not in EVENT_TYPES:
            raise ValueError("unsupported event type")
        if self.claim_type not in CLAIM_TYPES:
            raise ValueError("unsupported claim type")
        if self.date_from and self.date_to and self.date_to < self.date_from:
            raise ValueError("event date range is reversed")
        if not self.source_ids:
            raise ValueError("historical event requires at least one source")
        if not self.explanation.strip():
            raise ValueError("event explanation is required")


@dataclass(frozen=True)
class RulerTenure:
    tenure_id: str
    actor_id: str
    polity_id: str
    title: str
    start_date: Optional[date]
    end_date: Optional[date]
    accession_basis: str
    contested: bool
    source_ids: tuple[str, ...]

    def validate(self):
        if not self.tenure_id.strip() or not self.actor_id.strip() or not self.polity_id.strip():
            raise ValueError("tenure identity fields are required")
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValueError("tenure date range is reversed")
        if not self.source_ids:
            raise ValueError("ruler tenure requires sources")


@dataclass
class HistoricalRulerChronicle:
    actors: dict[str, HistoricalActor] = field(default_factory=dict)
    sources: dict[str, ChronicleSource] = field(default_factory=dict)
    events: dict[str, HistoricalDecisionEvent] = field(default_factory=dict)
    tenures: dict[str, RulerTenure] = field(default_factory=dict)

    @staticmethod
    def _unique(store, key, item):
        if key in store:
            raise ValueError(f"duplicate identifier: {key}")
        store[key] = item

    def add_actor(self, item):
        item.validate()
        self._unique(self.actors, item.actor_id, item)

    def add_source(self, item):
        item.validate()
        self._unique(self.sources, item.source_id, item)

    def _check_sources(self, source_ids):
        missing = [key for key in source_ids if key not in self.sources]
        if missing:
            raise ValueError(f"unknown source ids: {', '.join(missing)}")

    def add_event(self, item):
        item.validate()
        if any(actor not in self.actors for actor in item.actors):
            raise ValueError("event references unknown actor")
        self._check_sources(item.source_ids)
        self._unique(self.events, item.event_id, item)

    def add_tenure(self, item):
        item.validate()
        if item.actor_id not in self.actors:
            raise ValueError("tenure references unknown actor")
        self._check_sources(item.source_ids)
        self._unique(self.tenures, item.tenure_id, item)

    def timeline(self, start: Optional[date] = None, end: Optional[date] = None):
        result = []
        for event in self.events.values():
            if start and event.date_to and event.date_to < start:
                continue
            if end and event.date_from and event.date_from > end:
                continue
            result.append(event)
        return sorted(result, key=lambda event: (event.date_from or date.min, event.event_id))

    def events_for_actor(self, actor_id: str):
        if actor_id not in self.actors:
            raise KeyError(actor_id)
        return [event for event in self.timeline() if actor_id in event.actors]
