import pytest

from worldcore.justice_ingest_batch import (
    JusticeIngestBatchError,
    build_dry_run_batch,
    canonical_json_sha256,
)


def valid_record(**extra):
    row = {
        "soud": "Okresní soud v Mostě",
        "jednaciCislo": "14 C 263/2020-19",
        "datumVydani": "2020-09-22",
    }
    row.update(extra)
    return row


def test_batch_counts_imports_duplicates_and_quarantine():
    one = valid_record()
    two = valid_record(jednaciCislo="15 C 10/2020-2")
    result = build_dry_run_batch(
        [one, one.copy(), two, {"soud": "Soud"}], expected_count=4
    )
    assert result["expected"] == 4
    assert result["retrieved"] == 4
    assert result["imported"] == 2
    assert result["duplicates"] == 1
    assert result["rejected"] == 1
    assert result["quarantined"] == 1
    assert result["verified"] == 0
    assert result["count_matches_expected"] is True
    assert result["persistence_performed"] is False


def test_fingerprint_is_stable_across_key_order():
    assert canonical_json_sha256({"a": 1, "b": 2}) == canonical_json_sha256(
        {"b": 2, "a": 1}
    )


def test_expected_count_rejects_bool_and_negative():
    with pytest.raises(JusticeIngestBatchError):
        build_dry_run_batch([], expected_count=True)
    with pytest.raises(JusticeIngestBatchError):
        build_dry_run_batch([], expected_count=-1)


def test_non_json_values_are_quarantined():
    result = build_dry_run_batch([{"soud": "Soud", "jednaciCislo": "X",
                                   "bad": float("nan")}])
    assert result["retrieved"] == 1
    assert result["imported"] == 0
    assert result["quarantined"] == 1
    assert result["quarantine_records"][0]["source_fingerprint"] is None


def test_batch_does_not_claim_source_verification_or_storage():
    result = build_dry_run_batch([valid_record()])
    assert result["verified"] == 0
    assert result["persistence_performed"] is False
    assert result["batch_status"] == "dry_run"
