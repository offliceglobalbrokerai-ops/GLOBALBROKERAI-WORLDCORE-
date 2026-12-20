from __future__ import annotations

import gzip
import hashlib
import importlib.util
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parents[1] / "scripts" / "download_esbirka_open_data.py"
SPEC = importlib.util.spec_from_file_location("pico_esbirka_downloader", MODULE_PATH)
assert SPEC is not None and SPEC.loader is not None
DOWNLOADER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(DOWNLOADER)


def test_sha256_file_matches_standard_digest(tmp_path: Path) -> None:
    payload = b"PICO e-Sbirka integrity test"
    file_path = tmp_path / "payload.bin"
    file_path.write_bytes(payload)

    assert DOWNLOADER.sha256_file(file_path) == hashlib.sha256(payload).hexdigest()


def test_validate_gzip_accepts_complete_archive(tmp_path: Path) -> None:
    archive = tmp_path / "valid.jsonld.gz"
    with gzip.open(archive, "wb") as stream:
        stream.write(b'{"@graph": []}')

    DOWNLOADER.validate_gzip(archive)


def test_validate_gzip_rejects_truncated_archive(tmp_path: Path) -> None:
    archive = tmp_path / "truncated.jsonld.gz"
    archive.write_bytes(b"\x1f\x8b\x08\x00broken")

    try:
        DOWNLOADER.validate_gzip(archive)
    except (OSError, EOFError):
        return
    raise AssertionError("Truncated gzip archive must fail validation")


def test_source_url_accepts_only_official_https_host() -> None:
    assert DOWNLOADER.validate_source_url(
        "https://opendata.eselpoint.gov.cz/dataset.jsonld.gz"
    )
    assert not DOWNLOADER.validate_source_url(
        "http://opendata.eselpoint.gov.cz/dataset.jsonld.gz"
    )
    assert not DOWNLOADER.validate_source_url(
        "https://example.org/dataset.jsonld.gz"
    )
    assert not DOWNLOADER.validate_source_url(
        "https://opendata.eselpoint.gov.cz.example.org/dataset.jsonld.gz"
    )
    assert not DOWNLOADER.validate_source_url(
        "https://user:pass@opendata.eselpoint.gov.cz/dataset.jsonld.gz"
    )


def test_utc_timestamp_has_utc_offset() -> None:
    timestamp = DOWNLOADER.utc_now()
    assert timestamp.endswith("+00:00")


def test_importer_extracts_source_ids_from_jsonld_shapes() -> None:
    importer_path = MODULE_PATH.with_name("import_esbirka_open_data.py")
    importer_spec = importlib.util.spec_from_file_location("pico_esbirka_importer", importer_path)
    assert importer_spec is not None and importer_spec.loader is not None
    importer = importlib.util.module_from_spec(importer_spec)
    importer_spec.loader.exec_module(importer)

    assert importer.extract_source_id({"@id": "https://example.test/act/1"}) == "https://example.test/act/1"
    assert importer.extract_source_id({"iri": "urn:act:1"}) == "urn:act:1"
    assert importer.extract_source_id({"akt-iri": "urn:act:2"}) == "urn:act:2"
    assert importer.extract_source_id({"id": "record-3"}) == "record-3"
    assert importer.extract_source_id({"title": "no identifier"}) is None


def test_importer_initializes_sqlite_staging_schema(tmp_path: Path) -> None:
    import sqlite3

    importer_path = MODULE_PATH.with_name("import_esbirka_open_data.py")
    importer_spec = importlib.util.spec_from_file_location("pico_esbirka_importer_db", importer_path)
    assert importer_spec is not None and importer_spec.loader is not None
    importer = importlib.util.module_from_spec(importer_spec)
    importer_spec.loader.exec_module(importer)

    database = tmp_path / "pico.sqlite3"
    connection = sqlite3.connect(database)
    try:
        importer.init_db(connection)
        tables = {
            row[0] for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
        assert {"source_datasets", "source_records"} <= tables
    finally:
        connection.close()


def test_month_coverage_generator_creates_all_months_as_unchecked() -> None:
    generator_path = MODULE_PATH.with_name("init_legal_month_coverage.py")
    generator_spec = importlib.util.spec_from_file_location("pico_month_coverage", generator_path)
    assert generator_spec is not None and generator_spec.loader is not None
    generator = importlib.util.module_from_spec(generator_spec)
    generator_spec.loader.exec_module(generator)

    rows = generator.build_rows("CZ_ESBIRKA", "SB", "CZ", 2024, 2025)
    assert len(rows) == 24
    assert [row["month"] for row in rows[:12]] == list(range(1, 13))
    assert [row["month"] for row in rows[12:]] == list(range(1, 13))
    assert all(row["status"] == "not_checked" for row in rows)
    assert all(row["checked_at"] is None for row in rows)


def test_staging_database_validator_accepts_empty_initialized_database(tmp_path: Path) -> None:
    import sqlite3

    importer_path = MODULE_PATH.with_name("import_esbirka_open_data.py")
    importer_spec = importlib.util.spec_from_file_location("pico_esbirka_importer_validator", importer_path)
    assert importer_spec is not None and importer_spec.loader is not None
    importer = importlib.util.module_from_spec(importer_spec)
    importer_spec.loader.exec_module(importer)

    validator_path = MODULE_PATH.with_name("validate_legal_staging_db.py")
    validator_spec = importlib.util.spec_from_file_location("pico_staging_validator", validator_path)
    assert validator_spec is not None and validator_spec.loader is not None
    validator = importlib.util.module_from_spec(validator_spec)
    validator_spec.loader.exec_module(validator)

    database = tmp_path / "pico.sqlite3"
    connection = sqlite3.connect(database)
    try:
        importer.init_db(connection)
    finally:
        connection.close()

    result = validator.validate_database(database)
    assert result["valid"] is True
    assert result["integrity_check"] == "ok"
    assert result["foreign_key_errors"] == []
    assert result["dataset_count"] == 0
