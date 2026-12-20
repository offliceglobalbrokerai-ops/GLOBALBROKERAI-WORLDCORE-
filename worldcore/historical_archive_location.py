"""Structured locations and image references for historical archival materials.

This module stores references and provenance; it does not download, copy, or
relicense archival images.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from enum import Enum
from typing import Any


class AccessStatus(str, Enum):
    ONLINE_OPEN = "online_open"
    ONLINE_LOGIN = "online_login"
    ONSITE_ONLY = "onsite_only"
    REQUEST_REQUIRED = "request_required"
    RESTRICTED = "restricted"
    UNKNOWN = "unknown"


class EvidenceStatus(str, Enum):
    VERIFIED = "verified"
    REPORTED = "reported"
    UNVERIFIED = "unverified"
    NOT_FOUND = "not_found"


@dataclass(frozen=True)
class PhysicalArchiveLocation:
    institution: str
    repository_code: str | None = None
    city: str | None = None
    country: str = "CZ"
    fond_or_collection: str | None = None
    subfond: str | None = None
    inventory_number: str | None = None
    carton: str | None = None
    book_or_volume: str | None = None
    folio_or_page: str | None = None
    call_number: str | None = None
    shelfmark: str | None = None
    location_evidence_url: str | None = None
    evidence_status: EvidenceStatus = EvidenceStatus.UNVERIFIED


@dataclass(frozen=True)
class DigitalArchiveReference:
    portal_name: str
    record_url: str
    access_status: AccessStatus = AccessStatus.UNKNOWN
    image_sequence: str | None = None
    image_count: int | None = None
    download_allowed: bool | None = None
    terms_url: str | None = None
    checked_at: str | None = None
    evidence_status: EvidenceStatus = EvidenceStatus.UNVERIFIED


@dataclass(frozen=True)
class ArchivalImageAsset:
    asset_id: str
    archival_item_id: str
    image_url: str | None = None
    local_storage_uri: str | None = None
    image_role: str = "page_image"
    sequence_number: int | None = None
    original_or_derivative: str = "unknown"
    pixel_width: int | None = None
    pixel_height: int | None = None
    sha256: str | None = None
    photographer_or_digitizer: str | None = None
    digitization_date: str | None = None
    source_credit: str | None = None
    rights_status: str = "unknown"
    rights_evidence_url: str | None = None
    ocr_asset_id: str | None = None


@dataclass(frozen=True)
class HistoricalArchiveLocationRecord:
    record_id: str
    archival_item_id: str
    physical_locations: tuple[PhysicalArchiveLocation, ...] = ()
    digital_references: tuple[DigitalArchiveReference, ...] = ()
    image_assets: tuple[ArchivalImageAsset, ...] = ()
    last_verified_at: str | None = None
    verification_notes: str | None = None

    def validate(self) -> list[str]:
        errors: list[str] = []
        if not self.record_id.strip():
            errors.append("record_id is required")
        if not self.archival_item_id.strip():
            errors.append("archival_item_id is required")
        for location in self.physical_locations:
            if not location.institution.strip():
                errors.append("physical location institution is required")
        for reference in self.digital_references:
            if not reference.portal_name.strip() or not reference.record_url.strip():
                errors.append("digital reference requires portal_name and record_url")
            if reference.image_count is not None and reference.image_count < 0:
                errors.append("image_count cannot be negative")
        for asset in self.image_assets:
            if not asset.asset_id.strip() or not asset.archival_item_id.strip():
                errors.append("image asset identifiers are required")
            if asset.pixel_width is not None and asset.pixel_width <= 0:
                errors.append("pixel_width must be positive")
            if asset.pixel_height is not None and asset.pixel_height <= 0:
                errors.append("pixel_height must be positive")
            if asset.sha256 is not None and (
                len(asset.sha256) != 64
                or any(char not in "0123456789abcdefABCDEF" for char in asset.sha256)
            ):
                errors.append("sha256 must be a 64-character hexadecimal digest")
        return errors

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
