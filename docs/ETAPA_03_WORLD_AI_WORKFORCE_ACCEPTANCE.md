# Stage 03 — WORLD AI WORKFORCE external acceptance checklist

## Execution policy

Run all build, unit, integration, browser, security and acceptance checks in a separate local environment. Do not run GitHub Actions. Keep GitHub Free and work only on `worldcore-development`.

## Implemented in this development increment

- Built-in specialist catalogue with 12 worker profiles, declared capabilities, task types, autonomy level and profile version.
- Deterministic bounded work planner with explicit objective, task type and optional specialist selection (maximum four unique specialists), assigning a specialist to each of four workflow steps.
- SQLite persistence for personal work requests and approval decisions.
- Authenticated personal-workforce API: list workers, create/list/read requests, record approval/rejection, and execute an explicitly selected provider request.
- Execution runs three sequential specialist passes (scope, analysis, delivery, review), passing bounded prior output into the next pass through the existing provider-neutral AI orchestrator; no implicit provider selection or paid fallback.
- Consequential action categories are created in `awaiting_approval` and cannot enter the execution endpoint until approved.
- Personal request records are scoped to the authenticated owner; organization/tenant workforce endpoints are not implemented in this increment.
- Atomic database claim prevents concurrent duplicate execution; state transitions are planned/approved → running → succeeded/failed.
- Dedicated React workforce panel supports request creation, explicit provider selection, specialist assignment, history, workflow status and result review.
- Audit events are recorded for execution request and failure.

## Important implementation boundary

This increment is a governed workforce foundation, not a fully autonomous multi-agent runtime. The current execution path makes one bounded generation call using the selected specialist roles and plan. It does not yet execute each plan step as an independent agent, call external tools, run arbitrary code, send communications, make purchases, publish content or deploy software. The API intentionally returns generated text as a draft/result. No tool connector is available until a dedicated adapter, scoped permission, consent, audit, timeout and operational limits exist.

## External acceptance checks — not run

- [ ] Frontend workforce panel renders and loads catalogue, providers and personal request history.
- [ ] Provider selector only offers providers returned by the authenticated backend.
- [ ] A user can select zero to four specialists and see the resulting assigned four-step plan.
- [ ] Each step is executed as a separate provider call and receives only bounded previous-step output.
- [ ] Long provider responses are truncated to configured per-step and total result bounds.
- [ ] UI displays running, succeeded and failed states and allows result inspection.
- [ ] Concurrent run requests: exactly one request claims the record; all others receive conflict.
- [ ] Failure during any specialist step moves the request to failed and does not report success.
- [ ] Consequential action request remains blocked from execution even after approval unless a dedicated adapter is implemented.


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


## Updated implementation boundary

The workforce UI and sequential three-pass specialist workflow have been added to the development branch. Each pass is a separate generation call, but this is not yet a parallel multi-agent runtime with independent agent memory, tool execution, delegation or external actions. Organization/tenant team workflows, tool adapters, usage accounting and budget enforcement, cancellation, stale-run recovery and production security review remain incomplete. Tests remain intentionally unrun.


## Cancellation and operational limits — current boundary

- Cancellation is cooperative between model calls. It cannot interrupt a provider request already in progress; each call currently has a 60-second timeout.
- The current workflow has four fixed specialist steps, a maximum four specialists in the request, 20,000-character objective limit, 20,000-character per-step result cap and 60,000-character final result cap.
- Provider token usage and monetary cost are not metered by this layer yet; configure provider-side limits until workforce usage accounting is implemented.

- [ ] Daily request limit (30 per user) and active request limit (5 per user) are enforced atomically under concurrent submissions.
- [ ] Unsupported task categories are rejected; every UI category is accepted.

- [ ] Stale running requests older than 15 minutes are marked failed on queue access; stale cancellation requests are marked cancelled.
- [ ] Provider failure during a requested cancellation leaves the request cancelled rather than stuck in cancel_requested.

- [ ] Current specialist step is persisted and exposed in request history; UI progress matches the stored step number.
- [ ] Existing SQLite databases receive the current_step column through a safe startup migration.

- [ ] While a workflow is running, the workspace refreshes step progress and keeps the stop control available.
- [ ] Cancellation can be requested while the run request is still in progress from the same workspace session.
