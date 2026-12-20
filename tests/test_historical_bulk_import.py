import json
import pytest
from worldcore.historical_bulk_import import (
    HistoricalBulkImportError, import_historical_jsonl, iter_historical_jsonl,
)


def record(record_id="event:1"):
    return {
        "record_id": record_id,
        "jurisdiction_id": "jurisdiction:bohemia",
        "module_id": "historical:chronicle",
        "schema_version": "1.0",
        "source_ref": "archive:catalogue-entry-1",
        "payload": {"event_type": "treaty", "claim_status": "unverified"},
    }


def write_jsonl(path, records):
    path.write_text(
        "".join(json.dumps(item) + "\n" for item in records),
        encoding="utf-8",
    )


def test_streams_jsonl_records(tmp_path):
    path = tmp_path / "events.jsonl"
    write_jsonl(path, [record("event:1"), record("event:2")])
    assert [item["record_id"] for item in iter_historical_jsonl(path)] == [
        "event:1", "event:2"
    ]


def test_rejects_malformed_json_with_line_number(tmp_path):
    path = tmp_path / "bad.jsonl"
    path.write_text('{"valid": true}\n{bad json}\n', encoding="utf-8")
    iterator = iter_historical_jsonl(path)
    next(iterator)
    with pytest.raises(HistoricalBulkImportError, match="line 2"):
        next(iterator)


def test_rejects_non_object_json(tmp_path):
    path = tmp_path / "array.jsonl"
    path.write_text('[1, 2]\n', encoding="utf-8")
    with pytest.raises(HistoricalBulkImportError, match="JSON object"):
        list(iter_historical_jsonl(path))


def test_enforces_maximum_record_limit(tmp_path):
    path = tmp_path / "events.jsonl"
    write_jsonl(path, [record("event:1"), record("event:2")])
    with pytest.raises(HistoricalBulkImportError, match="limit 1 exceeded"):
        list(iter_historical_jsonl(path, max_records=1))


def test_import_uses_durable_batch_engine(tmp_path):
    path = tmp_path / "events.jsonl"
    write_jsonl(path, [record("event:1"), record("event:2")])
    result = import_historical_jsonl(
        path, tmp_path / "historical.sqlite3", checkpoint_interval=1, workers=1
    )
    assert result["committed_unique_records"] == 2
    assert result["durable"] is True
    assert result["historical_sources_verified"] is False
