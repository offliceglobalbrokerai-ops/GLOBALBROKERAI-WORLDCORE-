"""Source-grounded temporal map registry for historical places and properties.

Geometry is referenced, not interpreted. This module deliberately avoids
guessing historic boundaries from modern cadastral or administrative layers.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Optional


GEOMETRY_STATES = {"verified", "approximate", "schematic", "not_available"}
GEOMETRY_FORMATS = {"geojson", "wkt", "geopackage", "shapefile", "raster", "external_reference"}
SOURCE_STATES = {
    "original_map_inspected", "archival_catalogue", "published_map",
    "historical_description", "modern_reconstruction", "unverified",
}


@dataclass(frozen=True)
class HistoricalPlace:
    place_id: str
    historical_name: str
    place_type: str
    jurisdiction: str
    modern_name: Optional[str] = None
    modern_place_id: Optional[str] = None
    name_valid_from: Optional[date] = None
    name_valid_to: Optional[date] = None

    def validate(self) -> None:
        if not all(value.strip() for value in (
            self.place_id, self.historical_name, self.place_type, self.jurisdiction
        )):
            raise ValueError("place identity fields are required")
        if self.name_valid_from and self.name_valid_to and self.name_valid_to < self.name_valid_from:
            raise ValueError("historical name date range is reversed")


@dataclass(frozen=True)
class BoundarySnapshot:
    boundary_id: str
    subject_id: str
    subject_type: str
    valid_from: Optional[date]
    valid_to: Optional[date]
    geometry_state: str
    geometry_format: Optional[str]
    geometry_ref: Optional[str]
    crs: Optional[str]
    map_scale: Optional[str]
    source_id: str
    source_state: str
    uncertainty_note: str = ""

    def validate(self) -> None:
        if not self.boundary_id.strip() or not self.subject_id.strip() or not self.source_id.strip():
            raise ValueError("boundary_id, subject_id and source_id are required")
        if self.geometry_state not in GEOMETRY_STATES:
            raise ValueError("unsupported geometry state")
        if self.source_state not in SOURCE_STATES:
            raise ValueError("unsupported source state")
        if self.geometry_format is not None and self.geometry_format not in GEOMETRY_FORMATS:
            raise ValueError("unsupported geometry format")
        if self.valid_from and self.valid_to and self.valid_to < self.valid_from:
            raise ValueError("boundary validity range is reversed")
        if self.geometry_state == "not_available" and self.geometry_ref:
            raise ValueError("unavailable geometry cannot have a geometry reference")
        if self.geometry_state != "not_available" and not self.uncertainty_note and self.geometry_state != "verified":
            raise ValueError("uncertain geometry requires an uncertainty note")


@dataclass(frozen=True)
class PropertyMapEvent:
    event_id: str
    subject_id: str
    event_type: str
    event_date: Optional[date]
    from_party_id: Optional[str]
    to_party_id: Optional[str]
    source_ids: tuple[str, ...]
    linked_case_id: Optional[str] = None
    linked_asset_id: Optional[str] = None
    note: str = ""

    def validate(self) -> None:
        if not self.event_id.strip() or not self.subject_id.strip():
            raise ValueError("event_id and subject_id are required")
        if self.event_type not in {
            "boundary_change", "ownership_transfer", "division", "merger",
            "renaming", "jurisdiction_change", "confiscation", "restitution",
            "foundation", "dissolution", "unknown",
        }:
            raise ValueError("unsupported map event type")
        if not self.source_ids:
            raise ValueError("map events require at least one source")
        if self.from_party_id and self.to_party_id and self.from_party_id == self.to_party_id:
            raise ValueError("transfer parties must differ")


@dataclass
class HistoricalPropertyMap:
    places: dict[str, HistoricalPlace] = field(default_factory=dict)
    boundaries: dict[str, BoundarySnapshot] = field(default_factory=dict)
    events: dict[str, PropertyMapEvent] = field(default_factory=dict)

    def add_place(self, item: HistoricalPlace) -> None:
        item.validate()
        if item.place_id in self.places:
            raise ValueError("duplicate place_id")
        self.places[item.place_id] = item

    def add_boundary(self, item: BoundarySnapshot) -> None:
        item.validate()
        if item.subject_id not in self.places:
            raise ValueError("unknown place or property subject")
        if item.boundary_id in self.boundaries:
            raise ValueError("duplicate boundary_id")
        self.boundaries[item.boundary_id] = item

    def add_event(self, item: PropertyMapEvent) -> None:
        item.validate()
        if item.subject_id not in self.places:
            raise ValueError("unknown place or property subject")
        if item.event_id in self.events:
            raise ValueError("duplicate event_id")
        self.events[item.event_id] = item

    def boundaries_at(self, subject_id: str, on_date: date) -> list[BoundarySnapshot]:
        if subject_id not in self.places:
            raise KeyError(subject_id)
        matches = []
        for item in self.boundaries.values():
            if item.subject_id != subject_id:
                continue
            if item.valid_from and item.valid_from > on_date:
                continue
            if item.valid_to and item.valid_to < on_date:
                continue
            matches.append(item)
        return sorted(matches, key=lambda item: (item.valid_from or date.min, item.boundary_id))

    def timeline(self, subject_id: str) -> list[PropertyMapEvent]:
        if subject_id not in self.places:
            raise KeyError(subject_id)
        return sorted(
            (item for item in self.events.values() if item.subject_id == subject_id),
            key=lambda item: (item.event_date or date.min, item.event_id),
        )
