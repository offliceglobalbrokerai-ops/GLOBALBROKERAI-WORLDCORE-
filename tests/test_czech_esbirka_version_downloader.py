from __future__ import annotations

import hashlib
from types import SimpleNamespace

import pytest

from worldcore.czech_esbirka_version_downloader import (
    CzechESbirkaVersionDownloadError,
    CzechESbirkaVersionDownloader,
)
from worldcore.legal_raw_archive import LegalRawArchive


class FakeConnector:
    def _approved_source(self):
        return {"source_id": "CZ-ESBIRKA-REST"}

    @staticmethod
    def _validate_api_key(key):
        if not key:
            raise ValueError("missing key")
        return key


def test_download_archives_exact_informative_pdf(tmp_path):
    payload = b"%PDF-1.7\nsynthetic"
    seen = {}

    def transport(url, headers, timeout):
        seen["url"] = url
        seen["key"] = headers["esel-api-access-key"]
        return 200, payload, "application/pdf"

    archive = LegalRawArchive(tmp_path / "objects", tmp_path / "archive.db")
    downloader = CzechESbirkaVersionDownloader(
        FakeConnector(), archive, transport=transport
    )
    result = downloader.download(
        "/sb/2012/89/2024-04-01.PDF",
        api_key="runtime-secret",
        external_document_id="89/2012 Sb.",
        title="Občanský zákoník",
    )
    assert seen["url"] == "https://e-sbirka.gov.cz/sb/2012/89/2024-04-01.PDF"
    assert seen["key"] == "runtime-secret"
    assert result.content_sha256 == hashlib.sha256(payload).hexdigest()
    assert result.rights_status == "unknown"
    assert result.representation_status == "informative_not_binding"
    assert archive.read_content(result.archive_id) == payload


@pytest.mark.parametrize("path", [
    "/sb/2012/89/2024-02-30.PDF",
    "/sb/2012/89/2024-04-01.exe",
    "https://evil.example/sb/2012/89/2024-04-01.PDF",
    "/sb/2012/../89/2024-04-01.PDF",
    "/sb/2012/89/2024-04-01.PDF?x=1",
])
def test_invalid_stable_url_rejected(path):
    with pytest.raises(ValueError):
        CzechESbirkaVersionDownloader.validate_path(path)


def test_wrong_mime_type_rejected(tmp_path):
    archive = LegalRawArchive(tmp_path / "objects", tmp_path / "archive.db")
    downloader = CzechESbirkaVersionDownloader(
        FakeConnector(), archive,
        transport=lambda *args: (200, b"%PDF-data", "text/html"),
    )
    with pytest.raises(CzechESbirkaVersionDownloadError):
        downloader.download(
            "/sb/2012/89/2024-04-01.PDF", api_key="key",
            external_document_id="89/2012 Sb.", title="Test",
        )


def test_html_error_page_rejected(tmp_path):
    archive = LegalRawArchive(tmp_path / "objects", tmp_path / "archive.db")
    downloader = CzechESbirkaVersionDownloader(
        FakeConnector(), archive,
        transport=lambda *args: (200, b"<html>login</html>", "text/html"),
    )
    with pytest.raises(CzechESbirkaVersionDownloadError):
        downloader.download(
            "/sb/2012/89/2024-04-01.PDF", api_key="key",
            external_document_id="89/2012 Sb.", title="Test",
        )


def test_non_200_status_rejected(tmp_path):
    archive = LegalRawArchive(tmp_path / "objects", tmp_path / "archive.db")
    downloader = CzechESbirkaVersionDownloader(
        FakeConnector(), archive,
        transport=lambda *args: (404, b"missing", "text/plain"),
    )
    with pytest.raises(CzechESbirkaVersionDownloadError):
        downloader.download(
            "/sb/2012/89/2024-04-01.PDF", api_key="key",
            external_document_id="89/2012 Sb.", title="Test",
        )
