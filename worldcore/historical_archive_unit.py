"""Catalogue archival fonds down to series, volume, folio, and page level."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from enum import Enum
from typing import Any


class UnitLevel(str, Enum):
    FOND = "fond"
    SUBFOND = "subfond"
    SERIES = "series"
    FILE = "file"
    VOLUME = "volume"
    FOLIO = "folio"
    PAGE = "page"
    ITEM = "item"


@dataclass(frozen=True)
class ArchiveUnit:
    unit_id: str
    parent_unit_id: str | None
    level: UnitLevel
    title: str
    institution_id: str
    repository_code: str | None = None
    fond_code: str | None = None
    inventory_number: str | None = None
    call_number: str | None = None
    volume_number: str | None = None
    folio_number: str | None = None
    folio_side: str | None = None
    page_number: str | None = None
    date_from: str | None = None
    date_to: str | None = None
    language: str | None = None
    script: str | None = None
    physical_status: str = "unknown"
    description_source_url: str | None = None
    evidence_status: str = "unverified"

    def validate(self) -> list[str]:
        errors: list[str] = []
        if not self.unit_id.strip():
            errors.append("unit_id is required")
        if not self.title.strip():
            errors.append("title is required")
        if not self.institution_id.strip():
            errors.append("institution_id is required")
        if self.folio_side not in (None, "recto", "verso", "r", "v"):
            errors.append("folio_side must be recto, verso, r, or v")
        if self.date_from and self.date_to and self.date_from > self.date_to:
            errors.append("date_from must not be later than date_to")
        if self.level == UnitLevel.FOLIO and not self.volume_number:
            errors.append("folio unit requires volume_number")
        if self.level == UnitLevel.PAGE and not self.volume_number:
            errors.append("page unit requires volume_number")
        return errors

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ArchiveUnitImageLink:
    link_id: str
    unit_id: str
    image_asset_id: str
    viewer_page_index: int | None = None
    source_page_label: str | None = None
    relation_type: str = "depicts"
    confidence: float | None = None

    def validate(self) -> list[str]:
        errors: list[str] = []
        if not self.link_id or not self.unit_id or not self.image_asset_id:
            errors.append("link_id, unit_id, and image_asset_id are required")
        if self.viewer_page_index is not None and self.viewer_page_index < 0:
            errors.append("viewer_page_index cannot be negative")
        if self.confidence is not None and not 0 <= self.confidence <= 1:
            errors.append("confidence must be between 0 and 1")
        return errors
