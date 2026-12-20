from __future__ import annotations

import importlib.util
import json
import sqlite3
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parents[1] / "scripts" / "normalize_esbirka_acts.py"
SPEC = importlib.util.spec_from_file_location("pico_esbirka_normalizer", MODULE_PATH)
assert SPEC is not None and SPEC.loader is not None
NORMALIZER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(NORMALIZER)


def dataset_row() -> dict[str, object]:
    return {
        "source_url": "https://opendata.eselpoint.gov.cz/datove-sady-esbirka/002PravniAkt.jsonld.gz",
        "compressed_sha256": "a" * 64,
        "imported_at": "2026-12-20T12:00:00+00:00",
        "status": "imported",
    }


def test_normalize_maps_only_official_identity_fields() -> None:
    item = {
        "typ": "právní-akt",
        "iri": "https://eselpoint.gov.cz/eli/cz/sb/2024/1",
        "akt-číslo-předpisu": 1,
        "akt-rok-předpisu": "2024",
        "akt-sbírka-kód": "sb",
        "akt-citace": "1/2024 Sb.",
        "akt-název-vyhlášený": "Testovací zákon"
    }
    record, warnings = NORMALIZER.normalize_act(item, dataset_row())
    assert record is not None
    assert record["identity"]["official_title"] == "Testovací zákon"
    assert record["identity"]["act_number"] == "1"
    assert record["identity"]["collection_year"] == 2024
    assert record["temporal"]["effective_from"] is None
    assert record["temporal"]["repeal_status"] == "unknown"
    assert record["versions"] == []
    assert warnings == []


def test_normalize_rejects_missing_official_title_without_guessing() -> None:
    record, warnings = NORMALIZER.normalize_act(
        {"typ": "právní-akt", "iri": "urn:act:1"}, dataset_row()
    )
    assert record is None
    assert any("missing akt-název-vyhlášený" in warning for warning in warnings)


def test_normalize_database_requires_imported_source_dataset(tmp_path: Path) -> None:
    database = tmp_path / "stage.sqlite3"
    connection = sqlite3.connect(database)
    connection.executescript("""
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
    connection.commit()
    connection.close()
    try:
        NORMALIZER.normalize_database(database, tmp_path / "acts.jsonl")
    except RuntimeError as exc:
        assert "not present" in str(exc)
    else:
        raise AssertionError("Missing source dataset must fail closed")


def test_normalize_database_writes_jsonl_and_report(tmp_path: Path) -> None:
    database = tmp_path / "stage.sqlite3"
    connection = sqlite3.connect(database)
    connection.executescript("""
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
    d = dataset_row()
    connection.execute(
        "INSERT INTO source_datasets VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (NORMALIZER.DATASET, d["source_url"], "/tmp/source.gz", d["compressed_sha256"],
         123, d["imported_at"], "1.0.0", 1, 0, 0, "imported")
    )
    item = {
        "typ": "právní-akt", "iri": "https://example.test/eli/1",
        "akt-název-vyhlášený": "Zákon č. 1/2024 Sb.",
        "akt-číslo-předpisu": 1, "akt-rok-předpisu": "2024",
        "akt-sbírka-kód": "sb", "akt-citace": "1/2024 Sb."
    }
    connection.execute(
        "INSERT INTO source_records VALUES (?, ?, ?, ?, ?, ?)",
        (NORMALIZER.DATASET, item["iri"], "právní-akt",
         json.dumps(item, ensure_ascii=False), "b" * 64, d["imported_at"])
    )
    connection.commit()
    connection.close()

    output = tmp_path / "normalized" / "acts.jsonl"
    report = NORMALIZER.normalize_database(database, output)
    row = json.loads(output.read_text(encoding="utf-8").strip())
    assert report["normalized_records"] == 1
    assert row["identity"]["official_title"] == "Zákon č. 1/2024 Sb."
    assert output.with_suffix(".jsonl.report.json").is_file()
