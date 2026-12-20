"""Fetch and preserve individual e-Sbírka records without asserting reuse rights.

The harvester archives the exact API response as evidence. Rights remain unknown until
reviewed; therefore it deliberately does not create legal text versions or ingest receipts.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from .legal_raw_archive import LegalRawArchive, RawLegalDocument


class CzechESbirkaHarvestError(RuntimeError):
    """Raised when a source record cannot be safely archived."""


@dataclass(frozen=True)
class HarvestResult:
    external_document_id: str
    archive_id: str
    content_sha256: str
    byte_length: int
    rights_status: str
    legal_content_verified: bool = False
    temporal_version_created: bool = False


class CzechESbirkaTextHarvester:
    """Archive one exact official API response; never infer permission or legal effect."""

    def __init__(self, connector: Any, archive: LegalRawArchive) -> None:
        self.connector = connector
        self.archive = archive

    def harvest(self, stale_url: str, *, api_key: str) -> HarvestResult:
        document = self.connector.get_document(stale_url, api_key=api_key)
        response = document.response
        external_id = response.get("kodDokumentuSbirky")
        title = response.get("nazev")
        if not isinstance(external_id, str) or not external_id.strip():
            raise CzechESbirkaHarvestError("official document identifier is missing")
        if not isinstance(title, str) or not title.strip():
            raise CzechESbirkaHarvestError("official document title is missing")
        source_url = "https://e-sbirka.gov.cz" + (
            response.get("staleUrl") or document.request_path
        )
        metadata = {
            "title": title,
            "published_at_source": response.get("datumCasVyhlaseni"),
            "effective_from_source": response.get("datumUcinnostiOd"),
            "effective_until_source": response.get("datumUcinnostiDo"),
            "citation": response.get("zkracenaCitace"),
            "full_citation": response.get("uplnaCitace"),
            "text_type": response.get("typZneni"),
            "request_path": document.request_path,
            "connector_content_type": document.content_type,
            "rights_review_required": True,
        }
        try:
            archived = self.archive.archive(
                RawLegalDocument(
                    jurisdiction_id="CZ",
                    source_id=document.source_id,
                    external_document_id=external_id,
                    source_url=source_url,
                    rights_status="unknown",
                    media_type="application/json",
                    language="cs",
                    notes=json.dumps(metadata, ensure_ascii=False, sort_keys=True),
                ),
                document.raw_bytes,
            )
        except (ValueError, OSError, TypeError) as exc:
            raise CzechESbirkaHarvestError(
                f"raw source archive failed: {type(exc).__name__}"
            ) from exc
        return HarvestResult(
            external_document_id=external_id,
            archive_id=archived["archive_id"],
            content_sha256=archived["content_sha256"],
            byte_length=archived["byte_length"],
            rights_status=archived["rights_status"],
        )
