import pytest

from worldcore.historical_source_item_catalog import (
    HistoricalSourceError,
    HistoricalSourceItem,
    initial_medieval_czech_source_catalog,
)


def test_seed_sources_are_research_leads_not_imported_originals():
    catalog = initial_medieval_czech_source_catalog()
    summary = catalog.summary()
    assert summary["source_items"] >= 6
    assert summary["originals_inspected"] == 0
    assert summary["rights_unknown"] == summary["source_items"]


def test_1284_mandate_is_not_misrepresented_as_full_case_file():
    item = initial_medieval_czech_source_catalog().get("CZ-HIST-SOURCE-1284-MANDATE")
    assert item is not None
    assert item.content_status == "not_checked"
    assert "nejde o úplný soudní spis" in item.notes


def test_conflicting_duplicate_source_id_is_rejected():
    catalog = initial_medieval_czech_source_catalog()
    item = catalog.get("CZ-HIST-SOURCE-1284-MANDATE")
    assert item is not None
    altered = HistoricalSourceItem(
        **{**item.__dict__, "title": "Different title"}
    )
    with pytest.raises(HistoricalSourceError):
        catalog.add(altered)
