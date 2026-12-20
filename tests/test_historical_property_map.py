from datetime import date

import pytest

from worldcore.historical_property_map import (
    BoundarySnapshot,
    HistoricalPlace,
    HistoricalPropertyMap,
    PropertyMapEvent,
)


def sample_map():
    registry = HistoricalPropertyMap()
    registry.add_place(HistoricalPlace(
        place_id="place:estate",
        historical_name="Example Estate",
        place_type="estate",
        jurisdiction="Bohemian Crown Lands",
        modern_name="Example locality",
    ))
    return registry


def test_boundary_snapshot_is_returned_for_valid_date():
    registry = sample_map()
    boundary = BoundarySnapshot(
        boundary_id="boundary:1",
        subject_id="place:estate",
        subject_type="estate",
        valid_from=date(1700, 1, 1),
        valid_to=date(1750, 12, 31),
        geometry_state="approximate",
        geometry_format="geojson",
        geometry_ref="archive-image:map-1",
        crs="EPSG:5514",
        map_scale="1:28800",
        source_id="source:map-1",
        source_state="published_map",
        uncertainty_note="Boundary reconstructed from a published historical map.",
    )
    registry.add_boundary(boundary)
    assert registry.boundaries_at("place:estate", date(1720, 1, 1)) == [boundary]
    assert registry.boundaries_at("place:estate", date(1800, 1, 1)) == []


def test_unavailable_geometry_is_explicit():
    registry = sample_map()
    boundary = BoundarySnapshot(
        boundary_id="boundary:2",
        subject_id="place:estate",
        subject_type="estate",
        valid_from=None,
        valid_to=None,
        geometry_state="not_available",
        geometry_format=None,
        geometry_ref=None,
        crs=None,
        map_scale=None,
        source_id="source:catalogue",
        source_state="archival_catalogue",
    )
    registry.add_boundary(boundary)
    assert registry.boundaries["boundary:2"].geometry_state == "not_available"


def test_uncertain_geometry_requires_note():
    registry = sample_map()
    boundary = BoundarySnapshot(
        boundary_id="boundary:3",
        subject_id="place:estate",
        subject_type="estate",
        valid_from=None,
        valid_to=None,
        geometry_state="approximate",
        geometry_format="wkt",
        geometry_ref="geometry:approx-1",
        crs="EPSG:5514",
        map_scale=None,
        source_id="source:1",
        source_state="modern_reconstruction",
    )
    with pytest.raises(ValueError, match="uncertainty note"):
        registry.add_boundary(boundary)


def test_timeline_orders_events_and_requires_sources():
    registry = sample_map()
    later = PropertyMapEvent(
        event_id="event:2", subject_id="place:estate",
        event_type="ownership_transfer", event_date=date(1800, 1, 1),
        from_party_id="person:a", to_party_id="person:b",
        source_ids=("source:2",),
    )
    earlier = PropertyMapEvent(
        event_id="event:1", subject_id="place:estate",
        event_type="foundation", event_date=date(1700, 1, 1),
        from_party_id=None, to_party_id="institution:1",
        source_ids=("source:1",),
    )
    registry.add_event(later)
    registry.add_event(earlier)
    assert registry.timeline("place:estate") == [earlier, later]


def test_event_without_source_is_rejected():
    registry = sample_map()
    event = PropertyMapEvent(
        event_id="event:3", subject_id="place:estate",
        event_type="confiscation", event_date=None,
        from_party_id="person:a", to_party_id="institution:state",
        source_ids=(),
    )
    with pytest.raises(ValueError, match="at least one source"):
        registry.add_event(event)
