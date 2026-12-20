from __future__ import annotations

import importlib.util
import json
import sqlite3
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parents[1] / "scripts" / "normalize_esbirka_fragments.py"
SPEC = importlib.util.spec_from_file_location("pico_esbirka_fragments", MODULE_PATH)
assert SPEC is not None and SPEC.loader is not None
FRAGMENTS = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(FRAGMENTS)


def test_normalize_links_hierarchy_fragment_to_text_fragment(tmp_path: Path) -> None:
    db = tmp_path / "source.sqlite3"
    con = sqlite3.connect(db)
    con.row_factory = sqlite3.Row
    con.executescript("""
      CREATE TABLE source_datasets (
        dataset_name TEXT PRIMARY KEY, source_url TEXT, local_path TEXT,
        compressed_sha256 TEXT, compressed_bytes INTEGER, imported_at TEXT,
        parser_version TEXT, record_count INTEGER, duplicate_count INTEGER,
        missing_id_count INTEGER, status TEXT
      );
      CREATE TABLE source_records (
        dataset_name TEXT, source_item_id TEXT, entity_type TEXT,
        payload_json TEXT, payload_sha256 TEXT, imported_at TEXT
      );
    """)
    for name, digest in [
        (FRAGMENTS.VERSION_FRAGMENT_DATASET, "a" * 64),
        (FRAGMENTS.FRAGMENT_DATASET, "b" * 64),
    ]:
        con.execute(
            "INSERT INTO source_datasets VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (name, "https://example.test/" + name, "/tmp/" + name, digest,
             100, "2026-12-20T00:00:00Z", "1.0", 1, 0, 0, "imported")
        )
    version_fragment = {
        "typ": "právní-akt-znění-fragment",
        "iri": "urn:version-fragment:1",
        "znění-fragment-id": 12,
        "znění-fragment-předek": {"iri": "urn:version-fragment:parent"},
        "znění-fragment-citace": "§ 1",
        "znění-fragment-citace-text": "Paragraf 1",
        "znění-fragment-hierarchie": "/1/1",
        "znění-fragment-odlišná-účinnost": "2020-01-01",
        "právní-akt-fragment": {"iri": "urn:base-fragment:12", "fragment-id": 12},
        "právní-akt-odkaz": [{"iri": "urn:link:1", "odkaz-id": 1}],
    }
    base_fragment = {
        "typ": "právní-akt-fragment",
        "iri": "urn:base-fragment:12",
        "fragment-id": 12,
        "fragment-base-id": 12,
        "fragment-text": "Testovací znění paragrafu.",
        "cis-esb-typ-fragmentu-položka": "Paragraph",
        "právní-akt-binární-soubor": [{"iri": "urn:file:1", "binární-soubor-id": 1}],
    }
    for dataset, key, item in [
        (FRAGMENTS.VERSION_FRAGMENT_DATASET, "urn:version-fragment:1", version_fragment),
        (FRAGMENTS.FRAGMENT_DATASET, "urn:base-fragment:12", base_fragment),
    ]:
        con.execute(
            "INSERT INTO source_records VALUES (?, ?, ?, ?, ?, ?)",
            (dataset, key, item["typ"], json.dumps(item, ensure_ascii=False), "c" * 64, "2026-12-20T00:00:00Z")
        )
    con.commit()
    con.close()

    output = tmp_path / "fragments.jsonl"
    report = FRAGMENTS.normalize(db, output)
    row = json.loads(output.read_text(encoding="utf-8").strip())
    assert report["records_linked_to_text"] == 1
    assert row["fragment_text"] == "Testovací znění paragrafu."
    assert row["version_fragment_citation"] == "§ 1"
    assert row["parent_version_fragment_iri"] == "urn:version-fragment:parent"
    assert row["link_status"] == "linked"
    assert row["links"][0]["odkaz-id"] == 1


def test_reference_helper_preserves_id_and_iri() -> None:
    assert FRAGMENTS.refs([{"iri": "urn:link:1", "odkaz-id": 4}], "odkaz-id") == [
        {"iri": "urn:link:1", "odkaz-id": 4}
    ]


def test_fragment_join_requires_both_import_receipts(tmp_path: Path) -> None:
    db = tmp_path / "missing.sqlite3"
    con = sqlite3.connect(db)
    con.executescript("""
      CREATE TABLE source_datasets (
        dataset_name TEXT PRIMARY KEY, source_url TEXT, local_path TEXT,
        compressed_sha256 TEXT, compressed_bytes INTEGER, imported_at TEXT,
        parser_version TEXT, record_count INTEGER, duplicate_count INTEGER,
        missing_id_count INTEGER, status TEXT
      );
      CREATE TABLE source_records (
        dataset_name TEXT, source_item_id TEXT, entity_type TEXT,
        payload_json TEXT, payload_sha256 TEXT, imported_at TEXT
      );
    """)
    con.commit()
    con.close()
    try:
        FRAGMENTS.normalize(db, tmp_path / "out.jsonl")
    except RuntimeError as exc:
        assert "Required source dataset missing" in str(exc)
    else:
        raise AssertionError("Missing import receipt must fail closed")
