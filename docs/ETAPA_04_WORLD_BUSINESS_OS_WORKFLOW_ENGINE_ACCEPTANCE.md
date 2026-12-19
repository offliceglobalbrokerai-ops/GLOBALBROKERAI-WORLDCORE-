# WORLD WORKFLOW & AUTOMATION ENGINE — implementation and acceptance

Status: workflow definition, governance and durable run-state foundation committed; external execution adapters, scheduling/queue operations, UI and acceptance testing remain pending.
Target branch: `worldcore-development`.

## Delivered capabilities

### Definitions and versioning
- Tenant-scoped workflow definitions with 1–50 ordered steps.
- Each step declares a safe identifier, title, required capability, approval requirement and bounded retry count.
- Definition status can be activated/disabled with optimistic version checks.
- Runs snapshot the workflow definition version at creation.

### Governance and capabilities
- Organization-admin-only API for granting and revoking tenant-scoped worker capabilities.
- Workers can claim only steps for which they hold an active capability grant.
- Approval-required steps begin in `awaiting_approval`.
- Approval is restricted to organization admins through the API and the requester cannot approve their own run.
- Approval evidence reference and approver identity are recorded.

### Durable execution coordination
- Tenant-scoped workflow runs and ordered step records.
- Run creation requires an idempotency key. Replaying the same key and identical workflow/input returns the existing run; changed input is rejected.
- Workers claim a step under a bounded lease (15–900 seconds).
- Only the current lease owner can report an outcome; expired leases are rejected.
- Expired leases can be reclaimed, subject to maximum attempts.
- Sequential dependency: a step cannot be claimed until its preceding step succeeds.
- Bounded retries (1–10 attempts) and retry backoff (1–3600 seconds).
- Stable `action_idempotency_key` is exposed for each run/step so an external side-effect adapter can pass the same key to its provider on every attempt.
- Run cancellation is restricted to the original requester; it marks unfinished steps skipped and clears active worker leases.

### Audit and input safety
- Append-only audit history protected against update/delete.
- Bounded JSON input/result objects (64 KiB), finite numeric values only.
- Credential-like keys (passwords, tokens, secrets, API keys, private keys, authorization and cookies) are rejected in workflow input and result objects.
- Workflow step definitions cannot contain executable source code or arbitrary shell commands; they reference capability identifiers only.
- All API tenant identifiers are derived from authenticated organization access context.

## API routes

- `POST /organizations/{organization_id}/workflows`
- `GET /organizations/{organization_id}/workflows`
- `PATCH /organizations/{organization_id}/workflows/{workflow_id}/status`
- `POST /organizations/{organization_id}/workflow-capability-grants`
- `DELETE /organizations/{organization_id}/workflow-capability-grants/{grant_id}`
- `POST /organizations/{organization_id}/workflows/{workflow_id}/runs`
- `GET /organizations/{organization_id}/workflow-runs`
- `GET /organizations/{organization_id}/workflow-runs/{run_id}`
- `POST /organizations/{organization_id}/workflow-runs/{run_id}/steps/{step_key}/approve`
- `POST /organizations/{organization_id}/workflow-runs/{run_id}/steps/{step_key}/claim`
- `POST /organizations/{organization_id}/workflow-runs/{run_id}/steps/{step_key}/outcome`
- `POST /organizations/{organization_id}/workflow-runs/{run_id}/cancel`
- `GET /organizations/{organization_id}/workflow-audit/{entity_type}/{entity_id}`

## Explicit implementation boundaries

- This module is a durable workflow coordinator, not an autonomous side-effect executor. It does not run arbitrary code, shell commands, plugins or model-generated instructions.
- External workers, a durable queue/dispatcher and action-specific adapters still need implementation.
- External adapters must enforce their own provider authorization, pass the stable action idempotency key to downstream systems, and reconcile uncertain outcomes before retrying. This database cannot guarantee exactly-once behavior across remote systems.
- No scheduled triggers, cron engine, event bus, webhook delivery, dead-letter queue, distributed worker fleet, distributed locking or operational recovery console is included.
- Cancellation changes coordinator state but cannot stop a remote side effect already in flight; adapters need provider-specific cancellation or reconciliation.
- No workflow definition editing/branching, visual designer, nested subflows, compensation/saga engine or multi-approver quorum is included.
- Capability grants currently reference a principal identifier; identity lifecycle synchronization and service-account provisioning remain integration work.
- No specialized frontend screens, production PostgreSQL adapter, metrics, tracing or alerting are included.

## External acceptance checklist — not executed

- [ ] Tenant A cannot read, execute, approve, cancel or audit Tenant B workflows/runs.
- [ ] Non-admin members cannot create definitions, grant capabilities or approve steps.
- [ ] A requester cannot approve their own run.
- [ ] Missing/revoked capabilities block worker claims.
- [ ] A later step cannot be claimed before its predecessor succeeds.
- [ ] Stale versions and non-owner outcome submissions are rejected.
- [ ] Repeated run idempotency keys return the original run only for identical input.
- [ ] Credential-like fields, oversized JSON, non-finite numbers and invalid step definitions are rejected.
- [ ] Expired leases are recoverable without exceeding configured attempts.
- [ ] Retry backoff and maximum-attempt limits are enforced.
- [ ] Stable downstream idempotency keys remain identical across attempts.
- [ ] Only the original requester can cancel a run; cancellation clears active leases and prevents further claims.
- [ ] Audit history cannot be updated/deleted.
- [ ] Concurrent claim, crash recovery, backup/restore and migration behavior are externally verified.
- [ ] Worker adapters, provider idempotency, authorization, observability and security are independently reviewed.

No build, unit/integration/browser/security test or GitHub Actions workflow was run for this change.
