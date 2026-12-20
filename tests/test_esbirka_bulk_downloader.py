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
