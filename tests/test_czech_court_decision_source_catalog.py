from dataclasses import replace

import pytest

from worldcore.czech_court_decision_source_catalog import (
    CourtDecisionCatalogError,
    CzechCourtDecisionSourceCatalog,
    documented_huggingface_snapshot,
)


def test_documented_dataset_configs_are_kept_separate():
    catalog = documented_huggingface_snapshot()
    sources = catalog.list_sources()
    assert len(sources) == 2
    assert catalog.total_records() == 871_171
    assert {item["license_id"] for item in sources} == {
        "CC-BY-4.0", "CC-BY-NC-SA-4.0"
    }


def test_commercial_and_training_rights_are_not_collapsed():
    matrix = documented_huggingface_snapshot().license_matrix()
    justice = next(item for item in matrix if item["config"] == "justice")
    czcdc = next(item for item in matrix if item["config"] == "czcdc")
    assert justice["commercial_use"] == "permitted"
    assert justice["ai_training"] == "unknown"
    assert czcdc["commercial_use"] == "prohibited"
    assert czcdc["ai_training"] == "prohibited"


def test_duplicate_source_conflict_is_rejected():
    catalog = documented_huggingface_snapshot()
    source = catalog.get("HF-CZ-COURT-DECISIONS-JUSTICE")
    assert source is not None
    with pytest.raises(CourtDecisionCatalogError):
        catalog.add(replace(source, record_count=1))


def test_negative_count_is_rejected():
    catalog = documented_huggingface_snapshot()
    source = catalog.get("HF-CZ-COURT-DECISIONS-JUSTICE")
    assert source is not None
    with pytest.raises(CourtDecisionCatalogError):
        catalog.add(replace(source, source_id="BAD", record_count=-1))
