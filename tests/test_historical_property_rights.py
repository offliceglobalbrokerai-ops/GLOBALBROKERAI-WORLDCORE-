from datetime import date

import pytest

from worldcore.historical_property_rights import (
    HistoricalPropertyRegister,
    OwnershipEvent,
    PropertyAsset,
    PropertyDispute,
    PropertyEvidence,
)


def sample_register():
    register = HistoricalPropertyRegister()
    register.add_asset(PropertyAsset(
        asset_id="asset:1",
        asset_type="monastery_estate",
        historical_name="Estate of Example Monastery",
        place_name="Example village",
        jurisdiction="Bohemian Crown Lands",
    ))
    register.add_evidence(PropertyEvidence(
        evidence_id="evidence:1",
        source_title="Land register entry",
        repository_name="Example archive",
        evidence_state="archival_description",
    ))
    return register


def test_add_asset_evidence_and_ownership_event():
    register = sample_register()
    event = OwnershipEvent(
        event_id="event:1",
        asset_id="asset:1",
        event_type="donation",
        event_date_from=date(1400, 1, 1),
        event_date_to=None,
        actor_id="person:donor",
        role="owner",
        counterparty_id="institution:monastery",
        evidence_ids=("evidence:1",),
    )
    register.add_ownership_event(event)
    assert register.events_for_asset("asset:1") == [event]


def test_reject_event_without_source_evidence():
    register = sample_register()
    event = OwnershipEvent(
        event_id="event:2",
        asset_id="asset:1",
        event_type="confiscation",
        event_date_from=None,
        event_date_to=None,
        actor_id="institution:state",
        role="state_custodian",
        evidence_ids=("missing",),
    )
    with pytest.raises(ValueError, match="unknown evidence"):
        register.add_ownership_event(event)


def test_property_dispute_links_to_asset_and_evidence():
    register = sample_register()
    dispute = PropertyDispute(
        dispute_id="dispute:1",
        asset_id="asset:1",
        dispute_type="church_property",
        court_id="court:1",
        case_reference="reference:not_verified",
        parties=("institution:monastery", "person:claimant"),
        filed_date=date(1500, 1, 1),
        decision_date=date(1501, 1, 1),
        outcome_state="disputed",
        evidence_ids=("evidence:1",),
    )
    register.add_dispute(dispute)
    assert register.disputes_for_asset("asset:1") == [dispute]


def test_reject_reversed_dispute_dates():
    register = sample_register()
    dispute = PropertyDispute(
        dispute_id="dispute:2",
        asset_id="asset:1",
        dispute_type="inheritance",
        court_id=None,
        case_reference=None,
        parties=("person:1",),
        filed_date=date(1501, 1, 1),
        decision_date=date(1500, 1, 1),
    )
    with pytest.raises(ValueError, match="precedes"):
        register.add_dispute(dispute)
