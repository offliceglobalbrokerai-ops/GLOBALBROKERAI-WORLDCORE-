from datetime import date
import pytest
from worldcore.historical_ruler_chronicle import (
    ChronicleSource, HistoricalActor, HistoricalDecisionEvent,
    HistoricalRulerChronicle, RulerTenure,
)


def registry():
    data = HistoricalRulerChronicle()
    data.add_actor(HistoricalActor("actor:1", "Ruler One", "monarch", "House Example"))
    data.add_source(ChronicleSource(
        "source:1", "Charter", "original_charter", "Example archive",
        inspected_state="catalogued",
    ))
    return data


def event(event_id, day):
    return HistoricalDecisionEvent(
        event_id, "Territorial grant", "grant", day, day, "Prague",
        ("actor:1",), ("territory:1",), "royal domain", "granted fief",
        "documented_fact", "A charter records a grant.", ("new tenure",),
        ("source:1",),
    )


def test_add_and_order_chronicle_events():
    data = registry()
    late = event("event:2", date(1300, 1, 1))
    early = event("event:1", date(1200, 1, 1))
    data.add_event(late)
    data.add_event(early)
    assert data.timeline() == [early, late]


def test_event_must_have_known_actor_and_source():
    data = registry()
    item = event("event:3", date(1250, 1, 1))
    data.add_event(item)
    assert data.events_for_actor("actor:1") == [item]


def test_unknown_actor_rejected():
    data = registry()
    item = HistoricalDecisionEvent(
        "event:4", "Claim", "treaty", None, None, "Place",
        ("actor:missing",), (), None, None, "disputed",
        "A disputed claim.", (), ("source:1",),
    )
    with pytest.raises(ValueError, match="unknown actor"):
        data.add_event(item)


def test_tenure_requires_known_actor_and_source():
    data = registry()
    tenure = RulerTenure(
        "tenure:1", "actor:1", "polity:bohemia", "Duke",
        date(1200, 1, 1), date(1230, 1, 1), "hereditary succession",
        False, ("source:1",),
    )
    data.add_tenure(tenure)
    assert data.tenures["tenure:1"] == tenure


def test_reversed_event_dates_rejected():
    data = registry()
    item = event("event:5", date(1300, 1, 1))
    item = HistoricalDecisionEvent(
        item.event_id, item.title, item.event_type, date(1300, 1, 1),
        date(1200, 1, 1), item.place, item.actors, item.affected_territories,
        item.jurisdiction_before, item.jurisdiction_after, item.claim_type,
        item.explanation, item.consequences, item.source_ids,
    )
    with pytest.raises(ValueError, match="date range"):
        data.add_event(item)
