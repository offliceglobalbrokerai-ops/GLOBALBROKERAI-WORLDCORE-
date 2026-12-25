# AI Orchestrator 001 — subfunction registry integration

## Purpose

The 1,000-entry AI model-management catalogue is intended to be governed through
OMEGA Evidence & Subfunction Control Center. A catalogue entry is a traceable
requirement, not proof that its behavior exists.

## Current implementation

- `worldcore/ai/subfunction_registry.py` provides a durable SQLite registry.
- Entries carry a stable ID, area, name, description, dependencies, required
  permissions, lifecycle status, implementation reference, test reference,
  version, updater and timestamp.
- Status values are `planned`, `in_progress`, `implemented`, `verified`
  and `blocked`.
- `implemented` requires an implementation reference.
- `verified` requires both implementation and test references, and all declared
  dependencies must already be verified.
- Registration is idempotent and does not overwrite existing evidence.
- Every lifecycle change creates an audit event.
- The API currently exposes read-only summary, list, detail and audit endpoints
  under `/ai/orchestrator/subfunctions`.

## API

- `GET /ai/orchestrator/subfunctions/summary`
- `GET /ai/orchestrator/subfunctions?area_id=...&status=...&limit=100&offset=0`
- `GET /ai/orchestrator/subfunctions/{subfunction_id}`
- `GET /ai/orchestrator/subfunctions/{subfunction_id}/audit`

## Integration boundary

The registry uses the same SQLite database file as WORLDCORE and is initialized
with the application. This is the persistence foundation for the OMEGA evidence
integration. It does not yet write into OMEGA's own evidence journal, and the
1,000 catalogue definitions have not yet been seeded. Those are explicit
remaining tasks; an empty registry must never be reported as 1,000 implemented
functions.

## Remaining work

1. Import all 1,000 approved definitions with stable IDs and validated
   dependencies.
2. Connect lifecycle changes to OMEGA's authoritative evidence journal.
3. Add role-gated administrative status changes and approval workflow.
4. Add per-entry automated tests and implementation evidence.
5. Connect catalogue browsing and status controls to WORLDCORE IDE.
6. Verify backend tests and frontend build locally; no GitHub Actions are used.
