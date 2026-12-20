import gzip
import json
import sqlite3

import pytest

from worldcore.legal_ingest import SCHEMA
from worldcore.legal_ingest_stream import ingest_stream, iter_jsonld_records


def test_streams_jsonld_graph_across_small_chunks():
    payload = json.dumps({
        "@context": {"položky": "@graph"},
        "položky": [{"iri": "urn:one", "typ": "akt"}, {"iri": "urn:two", "typ": "akt"}],
    }, ensure_ascii=False)
    assert [r["iri"] for r in iter_jsonld_records(__import__("io").StringIO(payload), 7)] == [
        "urn:one", "urn:two"
    ]


def test_stream_import_gzip_in_batches(tmp_path):
    path = tmp_path / "large.jsonld.gz"
    data = {"položky": [
        {"iri": f"urn:{i}", "typ": "fragment", "fragment-text": f"Text {i}"}
        for i in range(13)
    ]}
    path.write_bytes(gzip.compress(json.dumps(data, ensure_ascii=False).encode("utf-8")))
    db = sqlite3.connect(tmp_path / "legal.sqlite3")
    db.executescript(SCHEMA)

    result = ingest_stream(db, path, "fragment", batch_size=3)
    assert result["records_seen"] == 13
    assert result["records_inserted"] == 13
    assert db.execute("SELECT COUNT(*) FROM source_record").fetchone()[0] == 13
    db.close()


def test_stream_rejects_missing_graph():
    with pytest.raises(ValueError, match="No supported JSON-LD array"):
        list(iter_jsonld_records(__import__("io").StringIO('{"@context":{}}')))
