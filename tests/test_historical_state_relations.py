from datetime import date

import pytest

from worldcore.historical_state_relations import (
    HistoricalState,
    HistoricalStateRelations,
    StateDebt,
    StateProceeding,
    StateSource,
    StateTreaty,
    Territory,
    TerritoryEvent,
)


def registry():
    result = HistoricalStateRelations()
    result.add_state(HistoricalState("state:a", "State A", "kingdom"))
    result.add_state(HistoricalState("state:b", "State B", "republic"))
    result.add_source(StateSource(
        "source:1", "Treaty publication", "Official gazette", "official_publication"
    ))
    result.add_territory(Territory("territory:1", "Border District", "district"))
    return result


def test_treaty_links_states_and_source():
    data = registry()
    treaty = StateTreaty(
        "treaty:1", "Peace Treaty", "peace",
        ("state:a", "state:b"), date(1800, 1, 1), date(1800, 2, 1),
        status="in_force", source_ids=("source:1",),
    )
    data.add_treaty(treaty)
    assert data.treaties["treaty:1"] == treaty


def test_territory_event_requires_known_legal_basis():
    data = registry()
    event = TerritoryEvent(
        "event:1", "territory:1", "cession", date(1810, 1, 1),
        "state:a", "state:b", ("treaty:missing",), ("source:1",),
    )
    with pytest.raises(ValueError, match="unknown treaty"):
        data.add_territory_event(event)


def test_state_debt_requires_source_and_known_debtor():
    data = registry()
    debt = StateDebt(
        "debt:1", "state:a", "creditor:bank", "war_loan",
        "100000", "gulden", date(1810, 1, 1), date(1820, 1, 1),
        "outstanding", source_ids=("source:1",),
    )
    data.add_debt(debt)
    assert data.debts_of_state("state:a") == [debt]


def test_debt_rejects_maturity_before_obligation():
    data = registry()
    debt = StateDebt(
        "debt:2", "state:a", "creditor:bank", "bond",
        "100", "gulden", date(1820, 1, 1), date(1810, 1, 1),
        "repaid", source_ids=("source:1",),
    )
    with pytest.raises(ValueError, match="maturity precedes"):
        data.add_debt(debt)


def test_interstate_proceeding_requires_two_known_parties_and_source():
    data = registry()
    case = StateProceeding(
        "case:1", "territorial", ("state:a", "state:b"),
        "International arbitration tribunal", "CASE-1",
        date(1900, 1, 1), date(1901, 1, 1), "decided",
        territory_ids=("territory:1",), source_ids=("source:1",),
    )
    data.add_proceeding(case)
    assert data.proceedings["case:1"] == case


def test_treaty_requires_distinct_parties():
    data = registry()
    treaty = StateTreaty(
        "treaty:bad", "Invalid", "peace",
        ("state:a", "state:a"), None, None, source_ids=("source:1",),
    )
    with pytest.raises(ValueError, match="two distinct"):
        data.add_treaty(treaty)
