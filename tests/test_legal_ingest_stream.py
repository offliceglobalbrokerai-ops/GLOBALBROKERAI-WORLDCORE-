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

def test_truncated_stream_rolls_back_all_batches_and_snapshot(tmp_path):
    path=tmp_path/'truncated.jsonld'
    path.write_text('{"položky":[{"iri":"urn:first","typ":"fragment"},{"iri":"urn:second"}',encoding='utf-8')
    db=sqlite3.connect(tmp_path/'atomic.sqlite3'); db.executescript(SCHEMA)
    with pytest.raises(ValueError,match='Unexpected end|Invalid or truncated'):
        ingest_stream(db,path,'fragment',batch_size=1)
    assert db.execute('SELECT COUNT(*) FROM source_record').fetchone()[0]==0
    assert db.execute('SELECT COUNT(*) FROM source_snapshot').fetchone()[0]==0
    db.close()

def test_stream_import_is_idempotent_after_success(tmp_path):
    path=tmp_path/'valid.jsonld'
    path.write_text('{"položky":[{"iri":"urn:stable","typ":"fragment"}]}',encoding='utf-8')
    db=sqlite3.connect(tmp_path/'repeat.sqlite3'); db.executescript(SCHEMA)
    first=ingest_stream(db,path,'fragment',batch_size=1)
    second=ingest_stream(db,path,'fragment',batch_size=1)
    assert first['records_inserted']==1
    assert second['records_unchanged']==1
    assert db.execute('SELECT COUNT(*) FROM source_record').fetchone()[0]==1
    db.close()

@pytest.mark.parametrize('payload', [
    '{"položky":[{"iri":"urn:a"}{"iri":"urn:b"}]}',
    '{"položky":[{"iri":"urn:a"},]}',
    '{"položky":[{"iri":"urn:a"}]} trailing-garbage',
    '{"položky":[{"iri":"urn:a"}]} {}',
] )
def test_stream_parser_rejects_malformed_array_and_trailing_data(payload):
    with pytest.raises(ValueError):
        list(iter_jsonld_records(__import__('io').StringIO(payload), chunk_size=5))

def test_stream_parser_accepts_empty_graph_and_whitespace_suffix():
    parsed=list(iter_jsonld_records(__import__('io').StringIO('{"položky": [ ] }  \n'),chunk_size=3))
    assert parsed==[]

def test_duplicate_identifiers_reject_snapshot_and_rollback(tmp_path):
    path=tmp_path/'duplicate.jsonld'
    path.write_text('{"položky":[{"iri":"urn:duplicate","v":1},{"iri":"urn:duplicate","v":2}]}',encoding='utf-8')
    db=sqlite3.connect(tmp_path/'duplicate.sqlite3'); db.executescript(SCHEMA)
    with pytest.raises(ValueError,match='Duplicate record identifier'):
        ingest_stream(db,path,'fragment',batch_size=1)
    assert db.execute('SELECT COUNT(*) FROM source_record').fetchone()[0]==0
    assert db.execute('SELECT COUNT(*) FROM source_snapshot').fetchone()[0]==0
    db.close()

def test_missing_or_blank_identifier_rejects_snapshot(tmp_path):
    for index, record in enumerate([{'typ':'fragment'}, {'iri':'   '}]):
        path=tmp_path/f'missing-{index}.jsonld'
        path.write_text(json.dumps({'položky':[record]}),encoding='utf-8')
        db=sqlite3.connect(tmp_path/f'missing-{index}.sqlite3'); db.executescript(SCHEMA)
        with pytest.raises(ValueError,match='stable iri/@id'):
            ingest_stream(db,path,'fragment',batch_size=1)
        assert db.execute('SELECT COUNT(*) FROM source_record').fetchone()[0]==0
        assert db.execute('SELECT COUNT(*) FROM source_snapshot').fetchone()[0]==0
        db.close()
