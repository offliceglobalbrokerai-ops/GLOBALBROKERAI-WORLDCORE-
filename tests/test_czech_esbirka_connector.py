import json

import pytest

from worldcore.czech_esbirka_connector import (
    CzechESbirkaConnector,
    CzechESbirkaConnectorError,
)
from worldcore.jurisdiction_sources import LegalSource, LegalSourceRegistry


def make_registry(tmp_path, *, status="active", jurisdiction="CZ"):
    registry = LegalSourceRegistry(tmp_path / "sources.db")
    registry.register(
        LegalSource(
            source_id="CZ-ESBIRKA-REST",
            jurisdiction_id=jurisdiction,
            publisher="Ministerstvo vnitra České republiky",
            base_url="https://api.e-sbirka.gov.cz",
            access_method="api",
            authority_level="official",
            status=status,
            authentication_required=True,
            terms_url="https://e-sbirka.gov.cz/restful-api",
            licence_id="CHECK_SOURCE_TERMS",
            connector_version="1.0.0",
        ),
        version=1,
    )
    return registry


def response_bytes():
    return json.dumps({
        "kodDokumentuSbirky": "89/2012 Sb.",
        "nazev": "Zákon občanský zákoník",
        "datumCasVyhlaseni": "2012-03-22T00:00:00+01:00",
        "datumUcinnostiOd": "2014-01-01",
        "staleUrl": "/sb/2012/89",
        "typZneni": "AKTUALNI",
        "novely": [],
    }).encode()


def test_fetches_document_using_encoded_stale_url_and_runtime_key(tmp_path):
    captured = {}

    def transport(url, headers, timeout):
        captured.update(url=url, headers=headers, timeout=timeout)
        return 200, response_bytes(), "application/json"

    connector = CzechESbirkaConnector(make_registry(tmp_path), transport=transport)
    result = connector.get_document("/sb/2012/89", api_key="runtime-secret")
    assert result.jurisdiction_id == "CZ"
    assert result.response["kodDokumentuSbirky"] == "89/2012 Sb."
    assert "%2Fsb%2F2012%2F89" in captured["url"]
    assert captured["headers"]["esel-api-access-key"] == "runtime-secret"


def test_rejects_unregistered_source(tmp_path):
    registry = LegalSourceRegistry(tmp_path / "sources.db")
    connector = CzechESbirkaConnector(registry, transport=lambda *_: (200, b"{}", "application/json"))
    with pytest.raises(CzechESbirkaConnectorError, match="not registered"):
        connector.get_document("/sb/2012/89", api_key="secret")


def test_rejects_inactive_source_before_transport(tmp_path):
    called = []
    connector = CzechESbirkaConnector(
        make_registry(tmp_path, status="reviewed"),
        transport=lambda *_: called.append(True) or (200, response_bytes(), "application/json"),
    )
    with pytest.raises(CzechESbirkaConnectorError, match="must be active"):
        connector.get_document("/sb/2012/89", api_key="secret")
    assert called == []


@pytest.mark.parametrize("path", [
    "sb/2012/89",
    "https://evil.example/sb/2012/89",
    "/sb/../secret",
    "/sb/2012/89?redirect=1",
])
def test_rejects_unsafe_stale_url(tmp_path, path):
    connector = CzechESbirkaConnector(
        make_registry(tmp_path),
        transport=lambda *_: (200, response_bytes(), "application/json"),
    )
    with pytest.raises(CzechESbirkaConnectorError):
        connector.get_document(path, api_key="secret")


def test_rejects_missing_api_key(tmp_path):
    connector = CzechESbirkaConnector(
        make_registry(tmp_path),
        transport=lambda *_: (200, response_bytes(), "application/json"),
    )
    with pytest.raises(CzechESbirkaConnectorError, match="API key"):
        connector.get_document("/sb/2012/89", api_key="")


def test_rejects_schema_drift(tmp_path):
    connector = CzechESbirkaConnector(
        make_registry(tmp_path),
        transport=lambda *_: (200, b'{"nazev":"Only title"}', "application/json"),
    )
    with pytest.raises(CzechESbirkaConnectorError, match="schema mismatch"):
        connector.get_document("/sb/2012/89", api_key="secret")


def test_rejects_non_json_and_non_200(tmp_path):
    connector = CzechESbirkaConnector(
        make_registry(tmp_path),
        transport=lambda *_: (200, b"<html/>", "text/html"),
    )
    with pytest.raises(CzechESbirkaConnectorError, match="not declared as JSON"):
        connector.get_document("/sb/2012/89", api_key="secret")


def test_metadata_preserves_amendment_and_temporal_fields(tmp_path):
    connector = CzechESbirkaConnector(
        make_registry(tmp_path),
        transport=lambda *_: (200, response_bytes(), "application/json"),
    )
    doc = connector.get_document("/sb/2012/89", api_key="secret")
    metadata = connector.to_ingest_metadata(doc)
    assert metadata["jurisdiction_id"] == "CZ"
    assert metadata["effective_from"] == "2014-01-01"
    assert metadata["text_version_type"] == "AKTUALNI"
    assert metadata["raw_sha256_required"] is True
