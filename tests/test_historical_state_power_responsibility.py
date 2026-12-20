from datetime import date
import pytest
from worldcore.historical_state_power_responsibility import (
    HistoricalStatePowerRegister, PublicInstitution, PublicOffice, StateAct,
    ResponsibilityFinding,
)


def registry():
    data = HistoricalStatePowerRegister()
    data.add_institution(PublicInstitution(
        "inst:crown", "Crown Chancellery", "central_administration",
        "jurisdiction:bohemia", date(1300, 1, 1), None,
    ))
    return data


def sample_act():
    return StateAct(
        "act:1", "Recorded royal order", "decree", "inst:crown",
        ("actor:ruler",), date(1350, 1, 1), date(1350, 1, 1), None,
        ("territory:1",), "customary authority", "Order summary",
        "Purpose stated in source", ("administrative consequence",), ("source:1",),
    )


def test_add_institution_and_state_act():
    data = registry()
    data.add_act(sample_act())
    assert data.acts_by_institution("inst:crown") == [sample_act()]


def test_office_requires_known_institution():
    data = registry()
    office = PublicOffice(
        "office:1", "Chancellor", "inst:missing", "actor:1",
        date(1340, 1, 1), None, "appointment", ("source:1",),
    )
    with pytest.raises(ValueError, match="unknown institution"):
        data.add_office(office)


def test_act_requires_documentary_source():
    data = registry()
    act = sample_act()
    act = StateAct(
        act.act_id, act.title, act.act_type, act.issuing_institution_id,
        act.responsible_actor_ids, act.issued_on, act.effective_from,
        act.effective_to, act.territory_ids, act.legal_basis,
        act.content_summary, act.claimed_purpose, act.effects, (),
    )
    with pytest.raises(ValueError, match="documentary sources"):
        data.add_act(act)


def test_finding_must_not_overstate_allegation_as_conviction():
    data = registry()
    data.add_act(sample_act())
    finding = ResponsibilityFinding(
        "finding:1", "actor:ruler", None, "historical_attribution",
        "alleged", "A chronicler accused the ruler.", "Chronicle author",
        None, ("act:1",), (), ("source:1",),
    )
    data.add_finding(finding)
    assert data.findings_for_act("act:1")[0].status == "alleged"


def test_duplicate_institution_rejected():
    data = registry()
    with pytest.raises(ValueError, match="duplicate"):
        data.add_institution(PublicInstitution(
            "inst:crown", "Duplicate", "office", "jurisdiction:bohemia"
        ))
