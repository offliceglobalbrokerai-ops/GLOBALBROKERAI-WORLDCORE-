"""Offline tests for the continuous validation ledger; all records are synthetic."""
import pytest

from worldcore.czech_legal_ai_continuous_validation import (
    CzechLegalAIContinuousValidationError,
    CzechLegalAIContinuousValidator,
)


def record(index):
    return {
        "record_id": f"synthetic-{index}",
        "record_type": "fixture",
        "jurisdiction_id": "CZ",
        "source_ref": f"https://example.invalid/fixture/{index}",
        "payload": {"fixture": True, "ordinal": index},
        "created_at": "2026-12-20T00:00:00Z",
    }


def test_ingests_500000_synthetic_records_in_single_batch():
    validator = CzechLegalAIContinuousValidator(batch_size=500000)
    result = validator.ingest((record(i) for i in range(500000)), "fixture-500k")
    assert result["received_count"] == 500000
    assert result["validated_count"] == 500000
    assert result["quarantined_count"] == 0
    assert validator.status() == {"validated": 500000, "quarantined": 0, "batches": 1}


def test_quarantines_invalid_record_without_dropping_batch():
    validator = CzechLegalAIContinuousValidator(batch_size=2)
    result = validator.ingest([record(1), {"record_id": "bad"}], "mixed")
    assert result["received_count"] == 2
    assert result["validated_count"] == 1
    assert result["quarantined_count"] == 1


def test_rejects_duplicate_ids_inside_batch():
    validator = CzechLegalAIContinuousValidator()
    result = validator.ingest([record(1), record(1)], "dupes")
    assert result["validated_count"] == 1
    assert result["quarantined_count"] == 1


def test_rejects_reused_batch_id():
    validator = CzechLegalAIContinuousValidator()
    validator.ingest([record(1)], "once")
    with pytest.raises(CzechLegalAIContinuousValidationError):
        validator.ingest([record(2)], "once")


def test_rejects_invalid_batch_size():
    with pytest.raises(CzechLegalAIContinuousValidationError):
        CzechLegalAIContinuousValidator(batch_size=500001)


def test_batch_hash_is_deterministic_for_same_input():
    left = CzechLegalAIContinuousValidator().ingest([record(1)], "left")
    right = CzechLegalAIContinuousValidator().ingest([record(1)], "right")
    assert left["batch_sha256"] == right["batch_sha256"]


def test_persists_batch_metadata():
    validator = CzechLegalAIContinuousValidator()
    result = validator.ingest([record(7)], "persist")
    assert validator.get_batch("persist")["batch_sha256"] == result["batch_sha256"]
