import pytest

from worldcore.historical_court_source_catalog import (
    HistoricalArchiveFond,
    HistoricalCourtCatalogError,
    HistoricalCourtSourceCatalog,
    documented_czech_historical_catalog,
)


def test_seed_catalog_has_historical_courts_and_fonds():
    catalog = documented_czech_historical_catalog()
    summary = catalog.coverage_summary()
    assert summary["court_entries"] >= 10
    assert summary["archival_fonds"] == 3
    assert catalog.get_court("CZ-HIST-APPEAL-COURT-PRAGUE") is not None


def test_bohemian_land_tables_are_marked_partly_extant():
    fond = documented_czech_historical_catalog().get_fond("NA-BOHEMIAN-LAND-TABLES")
    assert fond is not None
    assert fond.survival_status == "partly_extant"
    assert "1541" in fond.notes


def test_fond_must_reference_known_court():
    catalog = documented_czech_historical_catalog()
    fond = HistoricalArchiveFond(
        "BAD-FOND", "Národní archiv", "Test", None, None, "UNKNOWN-COURT",
        ("spisy",), "unknown", "https://example.invalid", ("test-source",)
    )
    with pytest.raises(HistoricalCourtCatalogError):
        catalog.add_fond(fond)


def test_conflicting_court_id_is_rejected():
    from dataclasses import replace
    catalog = documented_czech_historical_catalog()
    court = catalog.get_court("CZ-HIST-APPEAL-COURT-PRAGUE")
    assert court is not None
    with pytest.raises(HistoricalCourtCatalogError):
        catalog.add_court(replace(court, name_cs="Jiný soud"))
