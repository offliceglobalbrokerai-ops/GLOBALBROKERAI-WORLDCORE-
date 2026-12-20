"""Download dated e-Sbírka stable-URL representations into the raw archive.

The official stable-URL documentation describes PDF/XML/JSON/DOCX/ZIP downloads as
informative legal-act text. This component labels them as informative and never treats
them as the legally binding promulgated counterpart.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from datetime import date
from typing import Any, Callable
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from .legal_raw_archive import LegalRawArchive, RawLegalDocument


class CzechESbirkaVersionDownloadError(RuntimeError):
    """Raised when a dated stable-URL representation cannot be downloaded safely."""


@dataclass(frozen=True)
class DownloadedLegalRepresentation:
    stable_url: str
    format: str
    content_sha256: str
    byte_length: int
    archive_id: str
    rights_status: str = "unknown"
    representation_status: str = "informative_not_binding"
    legal_content_verified: bool = False


DownloadTransport = Callable[[str, dict[str, str], float], tuple[int, bytes, str]]


def _download_transport(url: str, headers: dict[str, str], timeout: float):
    request = Request(url, headers=headers, method="GET")
    try:
        with urlopen(request, timeout=timeout) as response:
            return response.status, response.read(), response.headers.get("Content-Type", "")
    except HTTPError as exc:
        raise CzechESbirkaVersionDownloadError(
            f"e-Sbírka download HTTP status {exc.code}"
        ) from exc
    except (URLError, TimeoutError) as exc:
        raise CzechESbirkaVersionDownloadError(
            f"e-Sbírka download transport failure: {type(exc).__name__}"
        ) from exc


class CzechESbirkaVersionDownloader:
    BASE_URL = "https://e-sbirka.gov.cz"
    FORMATS = {"PDF", "XML", "JSON", "DOCX", "ZIP"}
    MAX_BYTES = 50 * 1024 * 1024
    _PATH = re.compile(
        r"^/(sb|sm|ul|eu)/(\d{4})/([on]?\d{1,6})/(\d{4}-\d{2}-\d{2})\.(PDF|XML|JSON|DOCX|ZIP)$"
    )

    def __init__(
        self,
        connector: Any,
        archive: LegalRawArchive,
        *,
        transport: DownloadTransport | None = None,
        timeout: float = 30.0,
        max_bytes: int = MAX_BYTES,
    ) -> None:
        if not 0 < timeout <= 120:
            raise ValueError("timeout must be greater than 0 and at most 120 seconds")
        if not 1 <= max_bytes <= self.MAX_BYTES:
            raise ValueError("max_bytes must be between 1 byte and 50 MiB")
        self.connector = connector
        self.archive = archive
        self.transport = transport or _download_transport
        self.timeout = timeout
        self.max_bytes = max_bytes

    @classmethod
    def validate_path(cls, path: str) -> tuple[str, str, str, str]:
        if not isinstance(path, str) or len(path) > 300:
            raise ValueError("stable URL path is invalid")
        match = cls._PATH.fullmatch(path)
        if not match:
            raise ValueError("path must match a documented dated e-Sbírka download URL")
        collection, year, number, effective_date, extension = match.groups()
        date.fromisoformat(effective_date)
        if int(year) < 1918:
            raise ValueError("unsupported year in stable URL")
        return collection, year, number, effective_date, extension

    def download(
        self,
        stable_url_path: str,
        *,
        api_key: str,
        external_document_id: str,
        title: str,
    ) -> DownloadedLegalRepresentation:
        source = self.connector._approved_source()
        self.connector._validate_api_key(api_key)
        collection, year, number, effective_date, extension = self.validate_path(
            stable_url_path
        )
        if not isinstance(external_document_id, str) or not external_document_id.strip():
            raise ValueError("external_document_id is required")
        if not isinstance(title, str) or not title.strip():
            raise ValueError("title is required")
        url = self.BASE_URL + stable_url_path
        headers = {
            "Accept": "*/*",
            "esel-api-access-key": api_key.strip(),
            "User-Agent": "GLOBALBROKERAI-WORLDCORE/1.0.0",
        }
        try:
            status, payload, content_type = self.transport(url, headers, self.timeout)
        except CzechESbirkaVersionDownloadError:
            raise
        except Exception as exc:
            raise CzechESbirkaVersionDownloadError(
                f"download transport adapter failed: {type(exc).__name__}"
            ) from exc
        if status != 200:
            raise CzechESbirkaVersionDownloadError(
                f"unexpected e-Sbírka download HTTP status: {status}"
            )
        if not isinstance(payload, bytes) or not payload or len(payload) > self.max_bytes:
            raise CzechESbirkaVersionDownloadError("download is empty or exceeds size limit")
        if payload.lstrip().lower().startswith((b"<!doctype html", b"<html")):
            raise CzechESbirkaVersionDownloadError("received HTML instead of a document")
        media = {
            "PDF": "application/pdf",
            "XML": "application/xml",
            "JSON": "application/json",
            "DOCX": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "ZIP": "application/zip",
        }[extension]
        # Some gateways return generic binary MIME; reject only a declared contradictory type.
        declared = (content_type or "").split(";", 1)[0].strip().lower()
        allowed = {media, "application/octet-stream", "binary/octet-stream"}
        if declared and declared not in allowed:
            raise CzechESbirkaVersionDownloadError(
                f"unexpected content type for {extension}: {declared}"
            )
        source_path = f"https://e-sbirka.gov.cz/{collection}/{year}/{number}"
        metadata = (
            f"title={title.strip()};effective_date={effective_date};"
            f"format={extension};representation=informative_not_binding"
        )
        archived = self.archive.archive(
            RawLegalDocument(
                jurisdiction_id="CZ",
                source_id=source["source_id"],
                external_document_id=f"{external_document_id.strip()}@{effective_date}.{extension.lower()}",
                source_url=url,
                rights_status="unknown",
                media_type=media,
                language="cs",
                effective_from=f"{effective_date}T00:00:00+01:00",
                source_version=effective_date,
                notes=metadata,
            ),
            payload,
        )
        return DownloadedLegalRepresentation(
            stable_url=url,
            format=extension,
            content_sha256=hashlib.sha256(payload).hexdigest(),
            byte_length=len(payload),
            archive_id=archived["archive_id"],
        )
