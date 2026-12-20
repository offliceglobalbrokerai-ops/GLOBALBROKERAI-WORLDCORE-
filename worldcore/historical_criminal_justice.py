"""Evidence-aware register for historical crime, prosecution, punishment and state power."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from enum import Enum
from typing import Any


class AllegationStatus(str, Enum):
    REPORTED = "reported"
    ACCUSED = "accused"
    CHARGED = "charged"
    CONVICTED = "convicted"
    ACQUITTED = "acquitted"
    DISMISSED = "dismissed"
    PARDONED = "pardoned"
    UNKNOWN = "unknown"


class JusticeRole(str, Enum):
    SUSPECT = "suspect"
    ACCUSED = "accused"
    CONVICTED_PERSON = "convicted_person"
    VICTIM = "victim"
    WITNESS = "witness"
    INFORMANT = "informant"
    INVESTIGATOR = "investigator"
    PROSECUTOR = "prosecutor"
    JUDGE = "judge"
    JUROR = "juror"
    SENTENCER = "sentencer"
    EXECUTIONER = "executioner"
    PRISON_OFFICIAL = "prison_official"
    RULER = "ruler"
    STATE_OFFICIAL = "state_official"
    MILITARY_OFFICIAL = "military_official"
    OTHER = "other"


class EventType(str, Enum):
    OFFENCE_REPORTED = "offence_reported"
    INVESTIGATION = "investigation"
    ARREST = "arrest"
    INTERROGATION = "interrogation"
    TRIAL = "trial"
    VERDICT = "verdict"
    SENTENCE = "sentence"
    IMPRISONMENT = "imprisonment"
    EXECUTION = "execution"
    PARDON = "pardon"
    CONFISCATION = "confiscation"
    STATE_REPRESSION = "state_repression"
    OTHER = "other"


@dataclass(frozen=True)
class JusticeActor:
    actor_id: str
    display_name: str
    identity_type: str = "person"
    historical_name_form: str | None = None
    birth_date: str | None = None
    death_date: str | None = None
    office_or_title: str | None = None
    polity_or_authority_id: str | None = None
    identity_confidence: float | None = None


@dataclass(frozen=True)
class ActorParticipation:
    participation_id: str
    actor_id: str
    case_id: str
    role: JusticeRole
    allegation_status: AllegationStatus = AllegationStatus.UNKNOWN
    role_description: str | None = None
    source_record_id: str | None = None
    evidence_quote: str | None = None
    confidence: float | None = None


@dataclass(frozen=True)
class JusticeEvent:
    event_id: str
    case_id: str
    event_type: EventType
    date_or_period: str | None = None
    place: str | None = None
    authority_id: str | None = None
    description: str | None = None
    source_record_id: str | None = None
    legal_basis: str | None = None


@dataclass(frozen=True)
class HistoricalAuthority:
    authority_id: str
    name: str
    authority_type: str
    territory: str | None = None
    valid_from: str | None = None
    valid_to: str | None = None
    superior_authority_id: str | None = None
    source_record_id: str | None = None


@dataclass(frozen=True)
class JusticeEvidence:
    evidence_id: str
    case_id: str
    source_record_id: str
    supports_or_contradicts: str
    quotation_or_summary: str
    page_or_folio: str | None = None
    evidence_class: str = "primary_source"
    verification_status: str = "unverified"


@dataclass(frozen=True)
class HistoricalJusticeCase:
    case_id: str
    case_title: str
    offence_categories: tuple[str, ...] = ()
    actors: tuple[ActorParticipation, ...] = ()
    events: tuple[JusticeEvent, ...] = ()
    authorities: tuple[HistoricalAuthority, ...] = ()
    evidence: tuple[JusticeEvidence, ...] = ()

    def validate(self) -> list[str]:
        errors: list[str] = []
        if not self.case_id.strip():
            errors.append("case_id is required")
        if not self.case_title.strip():
            errors.append("case_title is required")
        actor_ids = {a.actor_id for a in self.actors}
        for participation in self.actors:
            if participation.case_id != self.case_id:
                errors.append("actor participation case_id mismatch")
            if participation.actor_id not in actor_ids:
                errors.append("actor reference is not present in case actor set")
            if participation.confidence is not None and not 0 <= participation.confidence <= 1:
                errors.append("participation confidence must be between 0 and 1")
            if participation.allegation_status == AllegationStatus.CONVICTED and participation.role not in (
                JusticeRole.CONVICTED_PERSON, JusticeRole.ACCUSED, JusticeRole.SUSPECT
            ):
                errors.append("conviction status is inconsistent with actor role")
        for event in self.events:
            if event.case_id != self.case_id:
                errors.append("event case_id mismatch")
        for evidence in self.evidence:
            if evidence.case_id != self.case_id:
                errors.append("evidence case_id mismatch")
            if not evidence.source_record_id.strip():
                errors.append("evidence source_record_id is required")
        return errors

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
