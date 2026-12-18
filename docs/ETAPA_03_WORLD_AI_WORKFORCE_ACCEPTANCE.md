# Stage 03 — WORLD AI WORKFORCE external acceptance checklist

## Execution policy

Run all build, unit, integration, browser, security and acceptance checks in a separate local environment. Do not run GitHub Actions. Keep GitHub Free and work only on `worldcore-development`.

## Implemented in this development increment

- Built-in specialist catalogue with 12 worker profiles, declared capabilities, task types, autonomy level and profile version.
- Deterministic bounded work planner with explicit objective, task type and optional specialist selection (maximum four unique specialists).
- SQLite persistence for personal work requests and approval decisions.
- Authenticated personal-workforce API: list workers, create/list/read requests, record approval/rejection, and execute an explicitly selected provider request.
- Execution uses the existing provider-neutral AI orchestrator; no implicit provider selection or paid fallback.
- Consequential action categories are created in `awaiting_approval` and cannot enter the execution endpoint until approved.
- Personal request records are scoped to the authenticated owner; organization/tenant workforce endpoints are not implemented in this increment.
- Audit events are recorded for execution request and failure.

## Important implementation boundary

This increment is a governed workforce foundation, not a fully autonomous multi-agent runtime. The current execution path makes one bounded generation call using the selected specialist roles and plan. It does not yet execute each plan step as an independent agent, call external tools, run arbitrary code, send communications, make purchases, publish content or deploy software. The API intentionally returns generated text as a draft/result. No tool connector is available until a dedicated adapter, scoped permission, consent, audit, timeout and operational limits exist.

## External acceptance checks — not run

- [ ] Import and application startup on supported Python versions.
- [ ] Worker catalogue contains all 12 unique, versioned specialist profiles.
- [ ] Unknown worker IDs, duplicate IDs and more than four selected workers are rejected.
- [ ] Empty and over-limit objectives are rejected.
- [ ] Work request persists and survives process restart.
- [ ] User A cannot read, decide or execute User B's personal work request.
- [ ] Missing/invalid account session is rejected.
- [ ] Missing or unregistered provider is rejected; no fallback occurs.
- [ ] Read-only and draft requests can be planned without executing a model.
- [ ] Consequential action categories enter `awaiting_approval`.
- [ ] Unapproved consequential requests cannot execute.
- [ ] Approval and rejection are attributable and persisted; repeated decisions are rejected.
- [ ] Rejected requests cannot execute.
- [ ] Approved requests can execute only through the explicitly configured provider.
- [ ] Provider failure does not mark a request successful and does not expose provider secrets.
- [ ] Execution state races do not create duplicate completion records.
- [ ] Tenant/organization isolation is designed and implemented before organization workforce launch.
- [ ] Prompt-injection, untrusted objective and output validation review.
- [ ] Resource limits, timeouts, cancellation, usage budgets and provider outage behavior.
- [ ] UI keyboard, accessibility, responsive layout and error states.
- [ ] Security review of approval bypass, ownership checks and API authentication.

## Current evidence

- Source files were written to `worldcore/ai/workforce.py` and integrated into `worldcore/app.py`.
- No build, test suite, runtime API check, browser test or security audit was run.
- Therefore implementation is partial and is not certified as passing.
