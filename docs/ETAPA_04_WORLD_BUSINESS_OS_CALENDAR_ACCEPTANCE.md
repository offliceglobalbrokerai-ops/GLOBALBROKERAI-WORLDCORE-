# WORLD BUSINESS OS — Calendar & Scheduling Acceptance

The calendar service stores organization-scoped events and optionally links them to projects. Timestamps must include an explicit timezone offset. Queries use interval overlap semantics: an event is returned when it intersects the requested window.

## External acceptance — not executed

- [ ] Member can create an event; viewer can only read; authorization is verified through organization membership.
- [ ] Timestamp without timezone is rejected.
- [ ] End timestamp must be later than start timestamp.
- [ ] Event window query returns overlapping events and excludes non-overlapping events.
- [ ] Organization isolation is verified for both event listing and project linking.
- [ ] Event status transition from scheduled to cancelled uses optimistic version checks.
- [ ] Stale updates are rejected without overwriting newer state.
- [ ] Calendar UI supports keyboard navigation, accessible labels, timezone display and responsive layouts.
- [ ] Notifications, recurrence, attendee invitations, external calendar sync and reminders are not yet implemented.
- [ ] Operational retention, export/deletion and audit policy are reviewed before production release.

No tests, builds, browser checks, security scans or GitHub Actions were executed.


## Specialized frontend workspace extension

Implemented in `frontend/src/ProjectCalendarPanel.tsx`:
- Calendar list for a rolling window around the current date.
- Event creation with local date/time inputs converted to timezone-aware UTC timestamps.
- Optional link to a project in the same organization.
- Cancellation uses optimistic event version checks.
- Calendar navigation opens the specialized workspace rather than the generic metadata editor.

External acceptance — pending:
- [ ] Create an event with a valid start/end range and verify UTC storage.
- [ ] Reject end times earlier than or equal to start times.
- [ ] Verify project links cannot cross organization boundaries.
- [ ] Verify overlapping-window query and cancellation version conflict.
- [ ] Verify timezone display, keyboard access, mobile layout and viewer/member role boundaries.
