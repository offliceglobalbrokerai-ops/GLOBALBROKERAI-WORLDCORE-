from __future__ import annotations

import importlib.util
import json
import sqlite3
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parents[1] / "scripts" / "export_esbirka_reference_vocabulary.py"
SPEC = importlib.util.spec_from_file_location("pico_esbirka_reference_vocabulary", MODULE_PATH)
assert SPEC is not None and SPEC.loader is not None
VOCAB = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(VOCAB)


def test_reference_walk_extracts_only_explicit_jsonld_iris() -> None:
    payload = {"iri": "urn:concept:1", "broader": {"iri": "urn:concept:parent"}, "label": "term"}
    assert list(VOCAB.references(payload)) == [
        ("$", "urn:concept:1"), ("$.broader", "urn:concept:parent")
    ]


def test_vocabulary_export_keeps_unimported_sets_explicit(tmp_path: Path) -> None:
    inventory = tmp_path / "inventory.json"
    inventory.write_text(json.dumps({
        "snapshot_date": "2026-12-20",
        "source_index": "https://example.test",
        "files": [
            {"name": "012CiselnikSbirka.jsonld.gz"},
            {"name": "030CzechVOCKoncept.jsonld.gz"}
        ]
    }), encoding="utf-8")
    db = tmp_path / "stage.sqlite3"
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
    name = "012CiselnikSbirka.jsonld.gz"
    con.execute(
        "INSERT INTO source_datasets VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (name, "https://example.test/012.gz", "/tmp/012.gz", "a" * 64, 10,
         "2026-12-20T00:00:00Z", "1.0", 1, 0, 0, "imported")
    )
    payload = {"iri": "urn:collection:1", "label": "Sbírka"}
    con.execute(
        "INSERT INTO source_records VALUES (?, ?, ?, ?, ?, ?)",
        (name, "urn:collection:1", "code", json.dumps(payload), "b" * 64, "2026-12-20T00:00:00Z")
    )
    con.commit()
    con.close()

    report = VOCAB.export(db, inventory, tmp_path / "out")
    assert report["datasets_total"] == 2
    assert report["datasets_exported"] == 1
    assert report["datasets_not_imported"] == 1
    assert report["datasets"][1]["status"] == "not_imported"
    raw = json.loads(Path(report["datasets"][0]["raw_output"]).read_text(encoding="utf-8").strip())
    assert raw["payload"] == payload
