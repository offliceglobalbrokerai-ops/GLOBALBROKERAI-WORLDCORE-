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
