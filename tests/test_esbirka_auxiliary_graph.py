from __future__ import annotations

import importlib.util
import json
import sqlite3
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parents[1] / "scripts" / "export_esbirka_auxiliary_graph.py"
SPEC = importlib.util.spec_from_file_location("pico_esbirka_aux_graph", MODULE_PATH)
assert SPEC is not None and SPEC.loader is not None
GRAPH = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(GRAPH)


def test_walk_references_only_emits_explicit_iris() -> None:
    payload = {
        "iri": "urn:source:1",
        "target": {"iri": "urn:target:1", "label": "target"},
        "items": [{"@id": "urn:target:2"}, {"label": "not a reference"}],
        "literal": "urn:not-inferred"
    }
    refs = list(GRAPH.walk_references(payload))
    assert ("$.target", "urn:target:1") in refs
    assert ("$.items[0]", "urn:target:2") in refs
    assert all(target != "urn:not-inferred" for _, target in refs)


def test_export_preserves_raw_payload_and_edges(tmp_path: Path) -> None:
    database = tmp_path / "stage.sqlite3"
    con = sqlite3.connect(database)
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
    name = GRAPH.DATASETS[0]
    con.execute(
        "INSERT INTO source_datasets VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (name, "https://example.test/data.gz", "/tmp/data.gz", "a" * 64, 10,
         "2026-12-20T00:00:00Z", "1.0", 1, 0, 0, "imported")
    )
    payload = {"iri": "urn:comment:1", "comment-target": {"iri": "urn:fragment:1"}, "text": "Comment"}
    con.execute(
        "INSERT INTO source_records VALUES (?, ?, ?, ?, ?, ?)",
        (name, "urn:comment:1", "comment", json.dumps(payload), "b" * 64, "2026-12-20T00:00:00Z")
    )
    con.commit()
    con.close()

    report = GRAPH.export(database, tmp_path / "out", [name])
    assert report["datasets"][0]["source_records_exported"] == 1
    assert report["datasets"][0]["explicit_iri_edges_exported"] == 1
    raw_path = Path(report["datasets"][0]["raw_output"])
    edge_path = Path(report["datasets"][0]["edge_output"])
    raw = json.loads(raw_path.read_text(encoding="utf-8").strip())
    edge = json.loads(edge_path.read_text(encoding="utf-8").strip())
    assert raw["payload"] == payload
    assert edge["source_iri"] == "urn:comment:1"
    assert edge["target_iri"] == "urn:fragment:1"
    assert edge["relationship_semantics"] == "unclassified_jsonld_reference"


def test_export_fails_closed_when_dataset_missing(tmp_path: Path) -> None:
    database = tmp_path / "empty.sqlite3"
    con = sqlite3.connect(database)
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
        GRAPH.export(database, tmp_path / "out", [GRAPH.DATASETS[0]])
    except RuntimeError as exc:
        assert "Required source dataset missing" in str(exc)
    else:
        raise AssertionError("Missing import receipt must fail closed")
