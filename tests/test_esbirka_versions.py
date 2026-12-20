from __future__ import annotations

import importlib.util
import json
import sqlite3
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parents[1] / "scripts" / "normalize_esbirka_versions.py"
SPEC = importlib.util.spec_from_file_location("pico_esbirka_versions", MODULE_PATH)
assert SPEC is not None and SPEC.loader is not None
VERSIONS = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(VERSIONS)


def source_dataset() -> dict[str, object]:
    return {
        "compressed_sha256": "c" * 64,
        "imported_at": "2026-12-20T12:00:00+00:00",
    }


def test_normalize_version_maps_official_temporal_fields() -> None:
    item = {
        "iri": "https://example.test/eli/cz/sb/2024/1/2024-01-01",
        "akt-iri": "https://example.test/eli/cz/sb/2024/1",
        "akt-citace": "1/2024 Sb.",
        "akt-název-vyhlášený": "Testovací zákon",
        "znění-id": 1,
        "znění-kód": "SB-2024-0001_2024-01-01",
        "znění-datum-účinnosti-od": "2024-01-01",
        "znění-datum-účinnosti-do": "2024-12-31",
        "znění-eli": "/eli/cz/sb/2024/1/2024-01-01",
        "znění-ročník": 2024,
        "cis-esb-typ-znění-položka": "KONSOL",
        "cis-esb-stav-vyhlášení-aktu-položka": "PUBLIKOV",
        "právní-akt-znění-fragment": [{"iri": "urn:fragment:1"}],
        "cis-esb-typ-znění": {"iri": "urn:type:KONSOL"},
        "cis-esb-stav-vyhlášení-aktu": {"iri": "urn:status:PUBLIKOV"},
        "znění-dokument-id": 60423,
        "znění-base-id": 10,
        "znění-vazba-akt": [{"vazba-akt-id": 5, "právní-akt-znění": {"iri": "urn:target:version"}, "cis-esb-typ-vazby-položka": "NOVELA_ZNENI"}]
    }
    record, warnings = VERSIONS.normalize_version(item, source_dataset())
    assert record is not None
    assert record["source_act_iri"].endswith("/2024/1")
    assert record["effective_from"] == "2024-01-01"
    assert record["effective_to"] == "2024-12-31"
    assert record["version_type"] == "consolidated"
    assert record["publication_status_code"] == "PUBLIKOV"
    assert record["version_fragment_iris"] == [{"iri": "urn:fragment:1"}]
    assert record["source_version_type_iri"] == "urn:type:KONSOL"
    assert record["publication_status_iri"] == "urn:status:PUBLIKOV"
    assert record["document_id"] == 60423
    assert record["act_relationships"][0]["target_version_iri"] == "urn:target:version"
    assert record["act_relationships"][0]["relationship_type_code"] == "NOVELA_ZNENI"
    assert warnings == []


def test_unknown_version_type_is_preserved_without_guessing() -> None:
    record, _ = VERSIONS.normalize_version(
        {"iri": "urn:version:1", "cis-esb-typ-znění-položka": "UNRECOGNIZED"},
        source_dataset()
    )
    assert record is not None
    assert record["version_type"] == "other"
    assert record["source_version_type_code"] == "UNRECOGNIZED"


def test_invalid_dates_are_null_and_reported() -> None:
    record, warnings = VERSIONS.normalize_version(
        {
            "iri": "urn:version:2",
            "znění-datum-účinnosti-od": "2024-99-99"
        },
        source_dataset()
    )
    assert record is not None
    assert record["effective_from"] is None
    assert any("invalid ISO date" in warning for warning in warnings)


def test_reference_iris_ignores_unrecognized_shapes() -> None:
    assert VERSIONS.reference_iris([
        {"iri": "urn:fragment:1"}, {"@id": "urn:fragment:2"}, "not-an-object", {}
    ]) == ["urn:fragment:1", "urn:fragment:2"]


def test_database_normalizer_fails_when_dataset_missing(tmp_path: Path) -> None:
    database = tmp_path / "empty.sqlite3"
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
        VERSIONS.normalize_database(database, tmp_path / "versions.jsonl")
    except RuntimeError as exc:
        assert "not present" in str(exc)
    else:
        raise AssertionError("Missing version source must fail closed")


def test_database_normalizer_exports_version_jsonl(tmp_path: Path) -> None:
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
    d = source_dataset()
    connection.execute(
        "INSERT INTO source_datasets VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (VERSIONS.DATASET, "https://example.test/source.gz", "/tmp/source.gz",
         d["compressed_sha256"], 10, d["imported_at"], "1.0.0", 1, 0, 0, "imported")
    )
    item = {"iri": "urn:version:1", "akt-iri": "urn:act:1",
            "znění-datum-účinnosti-od": "2020-01-01"}
    connection.execute(
        "INSERT INTO source_records VALUES (?, ?, ?, ?, ?, ?)",
        (VERSIONS.DATASET, "urn:version:1", "právní-akt-znění",
         json.dumps(item, ensure_ascii=False), "d" * 64, d["imported_at"])
    )
    connection.commit()
    connection.close()

    output = tmp_path / "versions.jsonl"
    report = VERSIONS.normalize_database(database, output)
    exported = json.loads(output.read_text(encoding="utf-8").strip())
    assert report["normalized_version_records"] == 1
    assert exported["source_act_iri"] == "urn:act:1"
    assert exported["effective_from"] == "2020-01-01"
    assert output.with_suffix(".jsonl.report.json").is_file()
