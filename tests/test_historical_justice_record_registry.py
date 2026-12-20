"""Offline tests for historical justice archive registry; fixtures are synthetic."""
import pytest

from worldcore.historical_justice_record_registry import (
    HistoricalJusticeArchiveError,
    HistoricalJusticeRecordRegistry,
)


def sample_record(**overrides):
    record = {
        "record_id": "HJA-0001",
        "jurisdiction_id": "CZ",
        "archive_repository": "Test archive",
        "archive_ref": "fonds/test/box-1",
        "record_type": "judgment",
        "title": "Synthetic historical judgment",
        "date_from": "1890-01-01",
        "date_to": "1890-01-01",
        "date_precision": "day",
        "access_status": "public",
        "rights_status": "unknown",
        "docket_number_raw": "A 123/1890",
        "metadata": {"fixture": True},
    }
    record.update(overrides)
    return record


def sample_unit(**overrides):
    unit = {
        "unit_id": "HJA-0001-S1",
        "record_id": "HJA-0001",
        "unit_type": "sentence",
        "sequence_number": 1,
        "page_or_folio": "folio 2r",
        "source_locator": "scan-001/page-2",
        "exact_text": "Toto je syntetická testovací věta.",
        "language": "cs",
        "transcription_method": "human",
        "verification_status": "reviewed",
    }
    unit.update(overrides)
    return unit


def test_registers_historical_record_and_preserves_docket_number():
    registry = HistoricalJusticeRecordRegistry()
    registry.register_record(sample_record())
    stored = registry.get_record("HJA-0001")
    assert stored["docket_number_raw"] == "A 123/1890"
    assert stored["original_content_verified"] if "original_content_verified" in stored else stored["original_sha256"] is None


def test_adds_sentence_level_transcription_with_hash():
    registry = HistoricalJusticeRecordRegistry()
    registry.register_record(sample_record())
    result = registry.add_text_unit(sample_unit())
    assert len(result["text_sha256"]) == 64
    assert registry.list_text_units("HJA-0001")[0]["exact_text"] == "Toto je syntetická testovací věta."


def test_rejects_text_for_restricted_record():
    registry = HistoricalJusticeRecordRegistry()
    registry.register_record(sample_record(access_status="restricted"))
    with pytest.raises(HistoricalJusticeArchiveError):
        registry.add_text_unit(sample_unit())


def test_rejects_reversed_date_interval():
    registry = HistoricalJusticeRecordRegistry()
    with pytest.raises(HistoricalJusticeArchiveError):
        registry.register_record(sample_record(date_from="1900-01-01", date_to="1800-01-01"))


def test_requires_rights_basis_for_assessed_rights():
    registry = HistoricalJusticeRecordRegistry()
    with pytest.raises(HistoricalJusticeArchiveError):
        registry.register_record(sample_record(rights_status="permitted"))


def test_rejects_duplicate_record_id():
    registry = HistoricalJusticeRecordRegistry()
    registry.register_record(sample_record())
    with pytest.raises(HistoricalJusticeArchiveError):
        registry.register_record(sample_record())


def test_rejects_duplicate_sentence_sequence():
    registry = HistoricalJusticeRecordRegistry()
    registry.register_record(sample_record())
    registry.add_text_unit(sample_unit())
    with pytest.raises(HistoricalJusticeArchiveError):
        registry.add_text_unit(sample_unit(unit_id="HJA-0001-S1B"))


def test_requires_review_evidence_for_verified_transcription():
    registry = HistoricalJusticeRecordRegistry()
    registry.register_record(sample_record())
    with pytest.raises(HistoricalJusticeArchiveError):
        registry.add_text_unit(sample_unit(verification_status="verified_against_original"))


def test_reports_incomplete_coverage_explicitly():
    registry = HistoricalJusticeRecordRegistry()
    result = registry.coverage_summary()
    assert result["record_count"] == 0
    assert result["historical_coverage_complete"] is False
