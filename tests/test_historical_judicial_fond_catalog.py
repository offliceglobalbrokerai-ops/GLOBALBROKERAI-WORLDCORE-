from worldcore.historical_judicial_fond_catalog import (
    HistoricalFond,
    HistoricalFondCatalogError,
    HistoricalJudicialFondCatalog,
    initial_national_archives_judicial_fonds,
)
import pytest


def test_national_archives_fonds_seed():
    catalog = initial_national_archives_judicial_fonds()
    summary = catalog.summary()
    assert summary["fonds"] == 7
    assert summary["digitized_partial"] == 1
    assert summary["originals_inspected"] == 0


def test_land_tables_keep_catalogue_dates_and_supplementary_date():
    fond = initial_national_archives_judicial_fonds().get("CZ-NA-LAND-TABLES")
    assert fond is not None
    assert (fond.date_from, fond.date_to, fond.supplementary_date) == ("1351", "1883", "1964")


def test_rejects_conflicting_fond_id():
    catalog = initial_national_archives_judicial_fonds()
    fond = catalog.get("CZ-NA-LAND-TABLES")
    assert fond is not None
    from dataclasses import replace
    with pytest.raises(HistoricalFondCatalogError):
        catalog.add(replace(fond, official_title="Neověřený jiný fond"))
