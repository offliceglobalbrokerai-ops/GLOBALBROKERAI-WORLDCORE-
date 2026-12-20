"""Read-only adapter for the official Czech e-Sbírka REST API.

The adapter requires an approved source-registry entry and a caller-supplied API
key. It never persists credentials, writes to e-Sbírka, or marks legal content
verified. HTTP transport is injectable for deterministic offline tests.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Callable
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlparse
from urllib.request import Request, urlopen


class CzechESbirkaConnectorError(RuntimeError):
    """Raised when the official source cannot be safely queried or parsed."""


@dataclass(frozen=True)
class ESbirkaDocument:
    jurisdiction_id: str
    source_id: str
    request_path: str
    response: dict[str, Any]
    raw_bytes: bytes
    content_type: str


Transport = Callable[[str, dict[str, str], float], tuple[int, bytes, str]]


def _stdlib_transport(url: str, headers: dict[str, str], timeout: float):
    request = Request(url, headers=headers, method="GET")
    try:
        with urlopen(request, timeout=timeout) as response:
            return response.status, response.read(), response.headers.get(
                "Content-Type", ""
            )
    except HTTPError as exc:
        body = exc.read(4096)
        raise CzechESbirkaConnectorError(
            f"e-Sbírka HTTP status {exc.code}: {body[:500]!r}"
        ) from exc
    except (URLError, TimeoutError) as exc:
        raise CzechESbirkaConnectorError(
            f"e-Sbírka transport failure: {exc}"
        ) from exc


class CzechESbirkaConnector:
    SOURCE_ID = "CZ-ESBIRKA-REST"
    JURISDICTION_ID = "CZ"
    BASE_URL = "https://api.e-sbirka.gov.cz"
    CONNECTOR_VERSION = "1.0.0"

    REQUIRED_DOCUMENT_FIELDS = (
        "kodDokumentuSbirky",
        "nazev",
        "datumCasVyhlaseni",
    )

    def __init__(
        self,
        source_registry: Any,
        *,
        transport: Transport | None = None,
        timeout: float = 20.0,
    ) -> None:
        if timeout <= 0 or timeout > 120:
            raise ValueError("timeout must be greater than 0 and at most 120 seconds")
        self.source_registry = source_registry
        self.transport = transport or _stdlib_transport
        self.timeout = timeout

    def _approved_source(self) -> dict[str, Any]:
        source = self.source_registry.get(self.SOURCE_ID)
        if not source:
            raise CzechESbirkaConnectorError("e-Sbírka source is not registered")
        if source.get("jurisdiction_id") != self.JURISDICTION_ID:
            raise CzechESbirkaConnectorError("source jurisdiction must be CZ")
        if source.get("status") != "active":
            raise CzechESbirkaConnectorError("e-Sbírka source must be active")
        if source.get("authority_level") != "official":
            raise CzechESbirkaConnectorError("e-Sbírka source must be official")
        if source.get("access_method") != "api":
            raise CzechESbirkaConnectorError("registered source access method must be api")
        if source.get("authentication_required") is not True:
            raise CzechESbirkaConnectorError(
                "source registry must explicitly require registered API authentication"
            )
        if source.get("base_url", "").rstrip("/") != self.BASE_URL:
            raise CzechESbirkaConnectorError("registered e-Sbírka API base URL mismatch")
        return source

    @staticmethod
    def _validate_api_key(api_key: str) -> str:
        if not isinstance(api_key, str) or not api_key.strip():
            raise CzechESbirkaConnectorError("registered e-Sbírka API key is required")
        if len(api_key) > 4096 or any(ord(char) < 33 for char in api_key):
            raise CzechESbirkaConnectorError("API key has an invalid format")
        return api_key.strip()

    @staticmethod
    def _validate_stale_url(stale_url: str) -> str:
        if not isinstance(stale_url, str) or not stale_url.startswith("/"):
            raise CzechESbirkaConnectorError("stale_url must be an absolute API path")
        parsed = urlparse(stale_url)
        if parsed.scheme or parsed.netloc or parsed.query or parsed.fragment:
            raise CzechESbirkaConnectorError("stale_url must be a path, not a URL")
        if ".." in stale_url.split("/") or len(stale_url) > 1000:
            raise CzechESbirkaConnectorError("stale_url contains unsafe path segments")
        return stale_url

    def get_document(self, stale_url: str, *, api_key: str) -> ESbirkaDocument:
        source = self._approved_source()
        key = self._validate_api_key(api_key)
        path = self._validate_stale_url(stale_url)
        encoded_path = quote(path, safe="")
        request_path = f"/dokumenty-sbirky/{encoded_path}"
        url = self.BASE_URL + request_path
        headers = {
            "Accept": "application/json",
            "esel-api-access-key": key,
            "User-Agent": f"GLOBALBROKERAI-WORLDCORE/{self.CONNECTOR_VERSION}",
        }
        try:
            status, raw, content_type = self.transport(url, headers, self.timeout)
        except CzechESbirkaConnectorError:
            raise
        except Exception as exc:
            raise CzechESbirkaConnectorError(
                f"e-Sbírka transport adapter failed: {type(exc).__name__}"
            ) from exc
        if status != 200:
            raise CzechESbirkaConnectorError(f"unexpected e-Sbírka HTTP status: {status}")
        if not isinstance(raw, bytes) or not raw or len(raw) > 25 * 1024 * 1024:
            raise CzechESbirkaConnectorError("e-Sbírka response body is empty or too large")
        if "json" not in (content_type or "").lower():
            raise CzechESbirkaConnectorError("e-Sbírka response is not declared as JSON")
        try:
            document = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise CzechESbirkaConnectorError("e-Sbírka returned invalid UTF-8 JSON") from exc
        if not isinstance(document, dict):
            raise CzechESbirkaConnectorError("e-Sbírka document response must be an object")
        missing = [
            field for field in self.REQUIRED_DOCUMENT_FIELDS
            if not isinstance(document.get(field), str) or not document[field].strip()
        ]
        if missing:
            raise CzechESbirkaConnectorError(
                "e-Sbírka response schema mismatch; missing fields: " + ",".join(missing)
            )
        if document.get("staleUrl") and document["staleUrl"] != path:
            raise CzechESbirkaConnectorError("e-Sbírka stale URL does not match request")
        return ESbirkaDocument(
            jurisdiction_id=self.JURISDICTION_ID,
            source_id=source["source_id"],
            request_path=request_path,
            response=document,
            raw_bytes=raw,
            content_type=content_type,
        )

    @staticmethod
    def to_ingest_metadata(document: ESbirkaDocument) -> dict[str, Any]:
        response = document.response
        return {
            "jurisdiction_id": document.jurisdiction_id,
            "source_id": document.source_id,
            "external_document_id": response["kodDokumentuSbirky"],
            "source_url": (
                "https://e-sbirka.gov.cz" + response.get("staleUrl", "")
                if response.get("staleUrl") else
                "https://e-sbirka.gov.cz" + document.request_path
            ),
            "published_at": response["datumCasVyhlaseni"],
            "effective_from": response.get("datumUcinnostiOd"),
            "document_title": response["nazev"],
            "short_citation": response.get("zkracenaCitace"),
            "full_citation": response.get("uplnaCitace"),
            "text_version_type": response.get("typZneni"),
            "amendments": response.get("novely", []),
            "raw_sha256_required": True,
            "legal_content_verified": False,
        }
