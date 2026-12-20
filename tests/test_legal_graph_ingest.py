import json
import sqlite3

from worldcore.legal_ingest import SCHEMA
from worldcore.legal_graph_ingest import ingest_source_records


def db_with_source_record():
    db = sqlite3.connect(":memory:")
    db.executescript(SCHEMA)
    record = {
        "typ": "právní-akt-znění-fragment",
        "iri": "urn:fragment:1",
        "znění-fragment-id": 1,
        "znění-fragment-hierarchie": "/1",
        "právní-akt-fragment": {"iri": "urn:text:1"},
    }
    payload = json.dumps(record, ensure_ascii=False)
    db.execute(
        """INSERT INTO source_record
        (source_name, source_record_id, record_type, payload_json, payload_sha256,
         first_seen_at, last_seen_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)""",
        ("version-fragments", "urn:fragment:1", record["typ"], payload,
         "sha256-example", "2026-12-20T00:00:00Z", "2026-12-20T00:00:00Z"),
    )
    db.commit()
    return db


def test_graph_ingest_maps_and_preserves_source_record():
    db = db_with_source_record()
    result = ingest_source_records(db)
    assert result["records_inserted"] == 1
    assert result["unmapped_records"] == 0
    row = db.execute(
        """SELECT record_family, source_payload_sha256, mapped_payload_json
           FROM normalized_legal_record"""
    ).fetchone()
    assert row[0] == "version_fragment"
    assert row[1] == "sha256-example"
    assert json.loads(row[2])["source_payload"]["iri"] == "urn:fragment:1"


def test_graph_ingest_is_idempotent():
    db = db_with_source_record()
    ingest_source_records(db)
    result = ingest_source_records(db)
    assert result["records_inserted"] == 0
    assert result["records_unchanged"] == 1


def test_graph_ingest_keeps_unknown_record_types_visible():
    db = sqlite3.connect(":memory:")
    db.executescript(SCHEMA)
    record = {"typ": "future-dataset-record", "iri": "urn:future:1"}
    db.execute(
        """INSERT INTO source_record
        (source_name, source_record_id, record_type, payload_json, payload_sha256,
         first_seen_at, last_seen_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)""",
        ("future", "urn:future:1", record["typ"], json.dumps(record),
         "hash", "2026-12-20", "2026-12-20"),
    )
    db.commit()
    result = ingest_source_records(db)
    assert result["unmapped_records"] == 1
    assert result["families"]["unmapped"] == 1
