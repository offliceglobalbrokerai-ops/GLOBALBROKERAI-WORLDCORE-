# AI Orchestrator 001 — subfunction registry integration

## Purpose

The 1,000-entry AI Orchestrator catalogue is governed through a persistent evidence registry intended to integrate with OMEGA Evidence & Subfunction Control Center. A catalogue entry is a traceable requirement, not proof that its behavior exists.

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
- The API exposes summary, list, detail and audit reads, plus an administrator-token-gated lifecycle status endpoint under `/ai/orchestrator/subfunctions`.
- `AIOrchestrator` is attached to the registry, lists entries, resolves only verified entries and rejects planned/unverified entries.
- WORLDCORE IDE includes a paginated, filterable catalogue panel with domain/status filters and implementation/test evidence display.

## API

- `GET /ai/orchestrator/subfunctions/summary`
- `GET /ai/orchestrator/subfunctions?area_id=...&status=...&limit=100&offset=0`
- `GET /ai/orchestrator/subfunctions/{subfunction_id}`
- `GET /ai/orchestrator/subfunctions/{subfunction_id}/audit`
- `POST /ai/orchestrator/subfunctions/{subfunction_id}/status` (requires `WORLDCORE_API_TOKEN` and implementation/test evidence)

## Integration boundary

The registry uses the same SQLite database file as WORLDCORE and is initialized with the application. The canonical catalogue seeds exactly 1,000 planned entries: 10 domains × 10 managed object types × 10 lifecycle operations. Startup seeding is idempotent and preserves lifecycle evidence. The Orchestrator rejects entries until their status is `verified`. The OMEGA component is a Git submodule; its current checked-in code exposes an offline code-integration prototype, not a compatible Evidence & Subfunction Control Center API. Therefore direct writes into OMEGA's authoritative journal remain an explicit integration blocker. No catalogue entry is marked implemented or verified merely because it was seeded.

## Remaining work

1. Confirm and refine the 1,000-entry taxonomy with the product owner.
2. Implement each subfunction's actual behavior and per-entry automated tests.
3. Integrate with OMEGA's authoritative evidence journal once that API is defined.
4. Replace the single configured administrator token with role-based reviewer/admin permissions.
5. Add safe reviewer controls to WORLDCORE IDE without exposing administrator credentials.
6. Verify backend tests and frontend build locally; no GitHub Actions are used.


## Verified handler execution boundary

- `worldcore/ai/handler_registry.py` provides an allowlist of trusted in-process handlers.
- Application code must register each handler explicitly against one subfunction ID.
- Dispatch checks the registry's current `verified` status every time; changing an entry back to `planned` or `blocked` prevents later dispatch without unregistering the handler.
- The first concrete capability is `ORC-0003` (intake request validation): it trims and validates prompt, explicit provider and model fields, and enforces a 100,000-character prompt limit. It performs no provider call or external action. The handler is registered as trusted application code at Orchestrator initialization, but remains blocked until its catalogue entry is verified.
- Handler input and output are data mappings. Outputs must be JSON-safe.
- Catalogue descriptions, implementation references and test references are never imported or evaluated as code. No shell, `eval`, dynamic module loading or implicit provider fallback is used.
- Automated tests are added in `tests/test_ai_subfunction_handlers.py`; they have not yet been executed in this environment.
