"""Register of historical public power, state acts and responsibility findings."""
from __future__ import annotations
from dataclasses import dataclass, field
from datetime import date
from typing import Optional

RESPONSIBILITY_TYPES = {
    "political", "constitutional", "administrative", "civil", "criminal",
    "military_command", "institutional", "historical_attribution", "unknown",
}
FINDING_STATUSES = {
    "alleged", "investigated", "charged", "adjudicated", "acquitted",
    "convicted", "officially_acknowledged", "historically_assessed", "unresolved",
}
ACT_TYPES = {
    "decree", "law", "ordinance", "administrative_order", "military_order",
    "judgment", "confiscation", "taxation", "execution", "appointment",
    "dismissal", "treaty_action", "state_policy", "other",
}


@dataclass(frozen=True)
class PublicInstitution:
    institution_id: str
    name: str
    institution_type: str
    jurisdiction_id: str
    valid_from: Optional[date] = None
    valid_to: Optional[date] = None
    predecessor_ids: tuple[str, ...] = ()
    successor_ids: tuple[str, ...] = ()
    note: str = ""

    def validate(self):
        if not all((self.institution_id.strip(), self.name.strip(),
                    self.institution_type.strip(), self.jurisdiction_id.strip())):
            raise ValueError("institution identity fields are required")
        if self.valid_from and self.valid_to and self.valid_to < self.valid_from:
            raise ValueError("institution date range is reversed")


@dataclass(frozen=True)
class PublicOffice:
    office_id: str
    title: str
    institution_id: str
    office_holder_actor_id: str
    start_date: Optional[date]
    end_date: Optional[date]
    authority_basis: str
    source_ids: tuple[str, ...]

    def validate(self):
        if not all((self.office_id.strip(), self.title.strip(),
                    self.institution_id.strip(), self.office_holder_actor_id.strip())):
            raise ValueError("office identity fields are required")
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValueError("office date range is reversed")
        if not self.authority_basis.strip() or not self.source_ids:
            raise ValueError("office authority basis and sources are required")


@dataclass(frozen=True)
class StateAct:
    act_id: str
    title: str
    act_type: str
    issuing_institution_id: str
    responsible_actor_ids: tuple[str, ...]
    issued_on: Optional[date]
    effective_from: Optional[date]
    effective_to: Optional[date]
    territory_ids: tuple[str, ...]
    legal_basis: str
    content_summary: str
    claimed_purpose: str
    effects: tuple[str, ...]
    source_ids: tuple[str, ...]

    def validate(self):
        if not all((self.act_id.strip(), self.title.strip(),
                    self.issuing_institution_id.strip(), self.content_summary.strip())):
            raise ValueError("state act identity and summary are required")
        if self.act_type not in ACT_TYPES:
            raise ValueError("unsupported state act type")
        if self.effective_from and self.effective_to and self.effective_to < self.effective_from:
            raise ValueError("act effective date range is reversed")
        if not self.source_ids:
            raise ValueError("state act requires documentary sources")


@dataclass(frozen=True)
class ResponsibilityFinding:
    finding_id: str
    subject_actor_id: Optional[str]
    subject_institution_id: Optional[str]
    responsibility_type: str
    status: str
    finding_body: str
    authority_or_author: str
    decided_on: Optional[date]
    linked_act_ids: tuple[str, ...]
    linked_proceeding_ids: tuple[str, ...]
    source_ids: tuple[str, ...]
    scope_note: str = ""

    def validate(self):
        if not self.finding_id.strip() or not self.finding_body.strip():
            raise ValueError("finding identity and body are required")
        if not self.subject_actor_id and not self.subject_institution_id:
            raise ValueError("finding must identify an actor or institution")
        if self.responsibility_type not in RESPONSIBILITY_TYPES:
            raise ValueError("unsupported responsibility type")
        if self.status not in FINDING_STATUSES:
            raise ValueError("unsupported finding status")
        if not self.authority_or_author.strip() or not self.source_ids:
            raise ValueError("finding authority and sources are required")


@dataclass
class HistoricalStatePowerRegister:
    institutions: dict[str, PublicInstitution] = field(default_factory=dict)
    offices: dict[str, PublicOffice] = field(default_factory=dict)
    acts: dict[str, StateAct] = field(default_factory=dict)
    findings: dict[str, ResponsibilityFinding] = field(default_factory=dict)

    @staticmethod
    def _insert(store, key, item):
        if key in store:
            raise ValueError(f"duplicate identifier: {key}")
        store[key] = item

    def add_institution(self, item: PublicInstitution):
        item.validate()
        self._insert(self.institutions, item.institution_id, item)

    def add_office(self, item: PublicOffice):
        item.validate()
        if item.institution_id not in self.institutions:
            raise ValueError("office references unknown institution")
        self._insert(self.offices, item.office_id, item)

    def add_act(self, item: StateAct):
        item.validate()
        if item.issuing_institution_id not in self.institutions:
            raise ValueError("act references unknown issuing institution")
        self._insert(self.acts, item.act_id, item)

    def add_finding(self, item: ResponsibilityFinding):
        item.validate()
        if item.subject_institution_id and item.subject_institution_id not in self.institutions:
            raise ValueError("finding references unknown institution")
        missing_acts = [key for key in item.linked_act_ids if key not in self.acts]
        if missing_acts:
            raise ValueError(f"finding references unknown acts: {', '.join(missing_acts)}")
        self._insert(self.findings, item.finding_id, item)

    def acts_by_institution(self, institution_id: str):
        if institution_id not in self.institutions:
            raise KeyError(institution_id)
        return [act for act in self.acts.values()
                if act.issuing_institution_id == institution_id]

    def findings_for_act(self, act_id: str):
        if act_id not in self.acts:
            raise KeyError(act_id)
        return [finding for finding in self.findings.values()
                if act_id in finding.linked_act_ids]
