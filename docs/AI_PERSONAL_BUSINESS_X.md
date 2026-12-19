# AI PERSONAL X and AI BUSINESS X

## Product boundary

AI PERSONAL X is the individual workspace for personal planning, calendar events, tasks, preferences, voice interaction, documents, communication and mobility.

AI BUSINESS X is the professional workspace for organization-scoped work, client processes, meetings, tasks, email and document workflows. Both products share WORLD CORE X services but must keep personal and organization data separated.

## Current implementation in this milestone

The first implementation slice adds an authenticated workspace API backed by the existing local SQLite database:

- Personal events: create, list, update and delete.
- Personal tasks: create, list, update and delete, with priority and completion state.
- Personal preferences: locale, timezone, concise/detailed response preference and preferred morning briefing time.
- Personal overview: returns the account's events, tasks and preferences.
- Business overview, events and tasks: organization membership is checked before access.
- Every personal read and mutation is scoped to the authenticated account.
- API session tokens are accepted through the Authorization bearer header.
- Event timestamps must be ISO 8601 and include an explicit timezone offset.
- No precise location, email contents, or external provider credentials are stored by this module.

The organization workspace currently scopes records to the creating member as well as the organization identifier. Shared team-wide business records and role-based write permissions require a later migration and must not be assumed to exist yet.

## Explicitly not implemented yet

The following are planned integrations, not working features in this milestone:

- Live public transport schedules, delay feeds, route planning and navigation.
- Automatic geolocation and geofencing.
- Background morning briefing scheduler and push delivery.
- Gmail, Microsoft 365, Outlook, WhatsApp, SMS and other external communications.
- Automatic email reading, drafting or sending.
- Native device-wide voice control, application launching and window management.
- Legal/medical professional workflows and regulated-data certification.
- AI-generated recommendations from live user data.
- Subscription billing, metering and production entitlements for these features.

These capabilities require provider-specific adapters, user consent, secrets management, rate limits, audit records, error handling and end-to-end tests. Sending messages or taking irreversible actions must require explicit user approval.

## API

All endpoints below require an authenticated account session:

- `GET /personal/overview`
- `GET|POST /personal/events`
- `PATCH|DELETE /personal/events/{event_id}`
- `GET|POST /personal/tasks`
- `PATCH|DELETE /personal/tasks/{task_id}`
- `GET|PUT /personal/preferences`
- `GET /business/overview?organization_id={id}`
- `GET|POST /business/events?organization_id={id}`
- `GET|POST /business/tasks?organization_id={id}`

The business endpoints verify organization membership. The current business write model is intentionally conservative and should be expanded only with explicit role checks and shared-workspace data semantics.

## Design rules

1. WORLD CORE X remains the shared execution and security foundation; do not introduce a second orchestrator.
2. Local-first behavior is the default. External providers are opt-in and must never silently fall back to paid services.
3. No GitHub Actions workflows are to be added or used for this project. Use the separately controlled verification process.
4. ARM64 compatibility must be preserved. Do not assume GPU availability or unsupported CPU instruction sets.
5. Every account's personal records must be isolated. Organization records require membership checks and must become fully tenant-isolated before collaborative production use.
6. Do not claim that a feature is complete until implementation, automated tests, security review and operational evidence are available.
7. Keep concise responses as the default assistant style; detailed explanations are provided when requested.

## Planned delivery sequence

1. Authenticated personal workspace and data model.
2. Responsive PERSONAL/BUSINESS web interface and installable PWA shell.
3. Organization-wide shared workspaces, roles and tenant-scoped audit.
4. Calendar synchronization adapters.
5. Transport provider adapters and route verification.
6. Email and communication adapters with approval-before-send.
7. Voice interface and platform-specific device controls.
8. Document editor, import/export and storage.
9. Morning briefing scheduler, push notifications and recovery.
10. Profession-specific modules, usage metering, commercial readiness and security review.

## PWA and native capability boundary

The web application provides a common responsive interface, a PWA manifest and an offline shell service worker. Actual installation support must be verified on each target browser/device. Background execution, periodic refresh, notifications, microphone access and operating-system integration vary by browser and platform. Full device-wide voice control and reliable background scheduling require native platform services or a separately deployed backend scheduler; they must not be promised from a PWA alone.


## Local verification

After installing the repository's Python development dependencies and frontend npm dependencies, run:

```bash
bash scripts/verify_assistant_workspace.sh
```

This runs the focused assistant API tests, Ruff checks for the new backend/test files, and the frontend production build. It does not invoke GitHub Actions. A successful result has not yet been recorded for this branch.
