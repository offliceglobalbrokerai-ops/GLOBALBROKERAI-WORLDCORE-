from __future__ import annotations

import pytest

from worldcore.project_work import ProjectWorkStore


def test_calendar_event_requires_timezone_and_positive_duration(tmp_path):
    store = ProjectWorkStore(tmp_path / "calendar.db")
    with pytest.raises(ValueError, match="timezone"):
        store.create_calendar_event(tenant_id="org-a", actor_id="u1", title="Review",
                                    starts_at="2027-01-10T10:00:00", ends_at="2027-01-10T11:00:00")
    with pytest.raises(ValueError, match="later"):
        store.create_calendar_event(tenant_id="org-a", actor_id="u1", title="Review",
                                    starts_at="2027-01-10T10:00:00Z", ends_at="2027-01-10T10:00:00Z")


def test_calendar_window_overlap_and_tenant_isolation(tmp_path):
    store = ProjectWorkStore(tmp_path / "calendar.db")
    event = store.create_calendar_event(tenant_id="org-a", actor_id="u1", title="Planning",
        starts_at="2027-01-10T10:00:00+01:00", ends_at="2027-01-10T11:00:00+01:00")
    assert event["status"] == "scheduled"
    found = store.list_calendar_events(tenant_id="org-a",
        from_at="2027-01-10T10:30:00+01:00", to_at="2027-01-10T12:00:00+01:00")
    assert len(found) == 1
    assert store.list_calendar_events(tenant_id="org-b",
        from_at="2027-01-10T09:00:00Z", to_at="2027-01-10T12:00:00Z") == []


def test_calendar_event_cancel_uses_version_check(tmp_path):
    store = ProjectWorkStore(tmp_path / "calendar.db")
    event = store.create_calendar_event(tenant_id="org-a", actor_id="u1", title="Review",
        starts_at="2027-01-10T10:00:00Z", ends_at="2027-01-10T11:00:00Z")
    updated = store.update_calendar_event(tenant_id="org-a", actor_id="u1",
        event_id=event["event_id"], expected_version=1, status="cancelled")
    assert updated["status"] == "cancelled"
    assert updated["version"] == 2
    with pytest.raises(ValueError, match="version conflict"):
        store.update_calendar_event(tenant_id="org-a", actor_id="u1",
            event_id=event["event_id"], expected_version=1, status="scheduled")


def test_calendar_event_cannot_link_cross_tenant_project(tmp_path):
    store = ProjectWorkStore(tmp_path / "calendar.db")
    project = store.create_project(tenant_id="org-a", actor_id="u1", name="Project")
    assert store.create_calendar_event(tenant_id="org-b", actor_id="u2", title="Foreign",
        starts_at="2027-01-10T10:00:00Z", ends_at="2027-01-10T11:00:00Z",
        project_id=project["project_id"]) is None


def test_calendar_overlap_normalizes_different_timezone_offsets(tmp_path):
    store = ProjectWorkStore(tmp_path / "calendar-timezones.db")
    event = store.create_calendar_event(
        tenant_id="org-a", actor_id="u1", title="Offset event",
        starts_at="2027-01-10T10:00:00+02:00",
        ends_at="2027-01-10T11:00:00+02:00",
    )
    assert event["starts_at"] == "2027-01-10T08:00:00.000000Z"
    found = store.list_calendar_events(
        tenant_id="org-a",
        from_at="2027-01-10T07:30:00Z",
        to_at="2027-01-10T08:30:00Z",
    )
    assert [item["event_id"] for item in found] == [event["event_id"]]
