from __future__ import annotations

import hashlib
import json
from types import SimpleNamespace

import pytest

from worldcore.czech_esbirka_text_harvester import (
    CzechESbirkaHarvestError,
    CzechESbirkaTextHarvester,
)
from worldcore.legal_raw_archive import LegalRawArchive


class FakeConnector:
    def __init__(self, response=None, raw=None):
        self.response = response or {
            "kodDokumentuSbirky": "/sb/2024/1",
            "nazev": "Testovací zákon",
            "datumCasVyhlaseni": "2024-01-02T10:00:00+01:00",
            "datumUcinnostiOd": "2024-02-01",
            "staleUrl": "/sb/2024/1",
            "zkracenaCitace": "1/2024 Sb.",
        }
        self.raw = raw or json.dumps(self.response).encode()

    def get_document(self, stale_url, *, api_key):
        assert stale_url == "/sb/2024/1"
        assert api_key == "test-key"
        return SimpleNamespace(
            response=self.response,
            raw_bytes=self.raw,
            source_id="CZ-ESBIRKA-REST",
            request_path="/dokumenty-sbirky/%2Fsb%2F2024%2F1",
            content_type="application/json",
        )


def test_harvest_archives_exact_bytes_and_keeps_rights_unknown(tmp_path):
    raw = b'{"official":"exact response"}'
    archive = LegalRawArchive(tmp_path / "objects", tmp_path / "archive.db")
    result = CzechESbirkaTextHarvester(FakeConnector(raw=raw), archive).harvest(
        "/sb/2024/1", api_key="test-key"
    )
    assert result.content_sha256 == hashlib.sha256(raw).hexdigest()
    assert result.byte_length == len(raw)
    assert result.rights_status == "unknown"
    assert result.legal_content_verified is False
    assert result.temporal_version_created is False
    stored = archive.read_content(result.archive_id)
    assert stored == raw
    record = archive.get(result.archive_id)
    assert record["rights_status"] == "unknown"
    assert record["jurisdiction_id"] == "CZ"


def test_repeated_harvest_is_idempotent(tmp_path):
    archive = LegalRawArchive(tmp_path / "objects", tmp_path / "archive.db")
    harvester = CzechESbirkaTextHarvester(FakeConnector(), archive)
    first = harvester.harvest("/sb/2024/1", api_key="test-key")
    second = harvester.harvest("/sb/2024/1", api_key="test-key")
    assert first.archive_id == second.archive_id
    assert first.content_sha256 == second.content_sha256


@pytest.mark.parametrize("response", [
    {"nazev": "Missing identifier"},
    {"kodDokumentuSbirky": "/sb/2024/1"},
])
def test_missing_identity_metadata_fails_closed(tmp_path, response):
    archive = LegalRawArchive(tmp_path / "objects", tmp_path / "archive.db")
    harvester = CzechESbirkaTextHarvester(FakeConnector(response=response), archive)
    with pytest.raises(CzechESbirkaHarvestError):
        harvester.harvest("/sb/2024/1", api_key="test-key")


def test_archive_failure_is_reported(tmp_path):
    class BrokenArchive:
        def archive(self, document, payload):
            raise OSError("disk failure")
    with pytest.raises(CzechESbirkaHarvestError):
        CzechESbirkaTextHarvester(FakeConnector(), BrokenArchive()).harvest(
            "/sb/2024/1", api_key="test-key"
        )
