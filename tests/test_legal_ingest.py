import gzip
import json
import sqlite3

from worldcore.legal_ingest import connect, ingest_file, records_from_jsonld


def test_records_from_czech_jsonld_graph():
    payload = {"položky": [{"iri": "urn:test:1", "typ": "právní-akt"}]}
    assert records_from_jsonld(payload) == payload["položky"]


def test_import_is_idempotent_and_updates_changed_record(tmp_path):
    source = tmp_path / "acts.jsonld"
    database = tmp_path / "legal.sqlite3"
    source.write_text(json.dumps({"položky": [
        {"iri": "urn:test:1", "typ": "právní-akt", "akt-název": "Zákon A"}
    ]}, ensure_ascii=False), encoding="utf-8")

    connection = connect(database)
    first = ingest_file(connection, source, "legal-act")
    second = ingest_file(connection, source, "legal-act")
    assert first["records_inserted"] == 1
    assert second["records_unchanged"] == 1

    source.write_text(json.dumps({"položky": [
        {"iri": "urn:test:1", "typ": "právní-akt", "akt-název": "Zákon B"}
    ]}, ensure_ascii=False), encoding="utf-8")
    third = ingest_file(connection, source, "legal-act")
    assert third["records_updated"] == 1
    assert connection.execute("SELECT COUNT(*) FROM source_record").fetchone()[0] == 1
    connection.close()


def test_import_gzip_snapshot(tmp_path):
    source = tmp_path / "fragments.jsonld.gz"
    content = json.dumps({"@graph": [{"@id": "urn:fragment:1", "@type": "fragment"}]}).encode()
    source.write_bytes(gzip.compress(content))
    connection = connect(tmp_path / "db.sqlite3")
    result = ingest_file(connection, source, "legal-act-fragment")
    assert result["records_inserted"] == 1
    connection.close()
