# WORLD CORE X — API Contract Blueprint

Date: 2026-12-18
Status: target API contract; endpoint list is proposed unless explicitly identified as existing.
Target branch: `worldcore-development`

## 1. Compatibility strategy

The repository currently exposes local FastAPI routes, some of which are not versioned and some of which are explicitly local/operator compatibility interfaces. Do not rename or break them in a bulk change.

New public contracts should use `/api/v1`. Existing local routes remain compatible until an endpoint inventory, migration plan, deprecation window and regression tests are approved. Do not expose legacy unscoped routes as public multi-tenant endpoints.

## 2. Shared request rules

- JSON UTF-8 for ordinary API payloads.
- Authenticated human requests use server-validated session credentials; machine clients use scoped service credentials.
- Derive actor and tenant context from the authenticated principal and membership checks.
- Client-supplied owner_id, tenant_id, role, actor_id or entitlement status is never authoritative.
- Validate payload size, field lengths, enumerations and finite numeric values.
- Use UTC RFC 3339 timestamps.
- Use opaque stable IDs; never expose sequential internal database IDs as authorization tokens.
- Mutating operations support an idempotency key where retries could duplicate work or money movement.
- Long-running work returns a durable resource ID and lifecycle state rather than holding an HTTP request open indefinitely.

## 3. Standard response and error shape

Success:
```json
{
  "data": {},
  "meta": {
    "request_id": "opaque-correlation-id",
    "schema_version": "1"
  }
}
```

Error:
```json
{
  "error": {
    "code": "permission_denied",
    "message": "The requested operation is not permitted.",
    "details": {},
    "request_id": "opaque-correlation-id"
  }
}
```

Do not expose stack traces, SQL, filesystem paths, secrets or internal provider responses to clients. Use stable machine-readable error codes.

Recommended status mapping:
- 400 malformed request or invalid transition.
- 401 missing/invalid authentication.
- 403 authenticated but not authorized.
- 404 resource absent or intentionally concealed across tenant boundaries.
- 409 idempotency or version conflict.
- 422 valid JSON with invalid domain fields.
- 429 quota/rate limit.
- 503 dependency unavailable.
- 504 upstream timeout.

## 4. API domain groups

These are proposed versioned public routes. They do not imply that the routes exist today.

| Context | Proposed route family | Key controls |
|---|---|---|
| Identity | /api/v1/identity/* | session lifecycle, MFA, recovery, rate limits |
| Workspaces | /api/v1/workspaces/* | membership and tenant scope |
| Kernel | /api/v1/kernel/* | platform operator/admin permissions |
| Workforce | /api/v1/workforce/tasks/* | owner scope, quotas, approval, execution-time recheck |
| Knowledge | /api/v1/knowledge/* | source provenance, visibility, consent |
| Integrations | /api/v1/integrations/* | scoped grants, secret references, connector review |
| Business | /api/v1/business/* | workspace membership |
| Marketplace | /api/v1/marketplace/* | listing review and sale-readiness |
| Commerce | /api/v1/commerce/* | signed provider events, ledger, idempotency |
| Documents | /api/v1/documents/* | file permissions, content scanning, retention |
| Intelligence | /api/v1/intelligence/* | tenant-scoped data and provenance |
| Jurisdiction | /api/v1/jurisdictions/* | reviewed admin roles, evidence, versioned rules |
| Security | /api/v1/security/* | security operator scope, append-only audit |
| Operations | /api/v1/operations/* | operator-only telemetry and incident permissions |

## 5. Workforce lifecycle contract

Proposed resources:
- POST /api/v1/workforce/tasks — create a task.
- GET /api/v1/workforce/tasks — list only tasks visible to the authenticated principal.
- GET /api/v1/workforce/tasks/{task_id} — detail with owner/tenant check.
- POST /api/v1/workforce/tasks/{task_id}/approve — explicit approval of the specified scope.
- POST /api/v1/workforce/tasks/{task_id}/reject — reject with reason.
- POST /api/v1/workforce/tasks/{task_id}/run — enqueue or claim execution.
- POST /api/v1/workforce/tasks/{task_id}/cancel — cooperative cancellation.
- GET /api/v1/workforce/tasks/{task_id}/events — authorized progress events.

Every run rechecks principal, tenant membership, provider availability, task state, capability grants, quotas and side-effect authorization. Approval must name the action scope and expire where appropriate. A task approval does not authorize unrelated external actions.

## 6. Pagination, filtering and concurrency

Collection endpoints should support bounded `limit` and opaque `cursor`; maximum page size is documented per route. Filters must be allowlisted. Sort order must be stable. Use ETags or explicit version fields for concurrent updates. Never accept arbitrary SQL field names or expressions from clients.

## 7. Idempotency and webhook rules

For payment, order, payout, invitation, task creation and other retryable writes:
- Require an idempotency key with documented scope and retention.
- Persist the key, request digest and resulting resource in the same transaction.
- Repeating the same key and payload returns the original result.
- Repeating the same key with a different payload returns 409.
- Provider webhooks require signature verification, timestamp/replay checks and unique provider event IDs.
- Webhook processing is asynchronous and idempotent; retries cannot duplicate ledger or entitlement transitions.

## 8. Events and audit envelope

Internal events use:
```json
{
  "event_id": "opaque-id",
  "event_type": "workforce.task.completed",
  "schema_version": 1,
  "occurred_at": "2026-12-18T12:00:00Z",
  "actor_id": "authenticated-principal",
  "tenant_id": "authorized-tenant-or-null",
  "correlation_id": "request-or-workflow-id",
  "resource": {"type": "workforce_task", "id": "opaque-id"},
  "data": {}
}
```

Consumers must be idempotent. Event data must be minimized and classified. Audit events must not contain credentials, full payment details or unnecessary sensitive content. Durable outbox delivery is preferred for cross-context side effects.

## 9. API security baseline

- Authentication and authorization are distinct.
- Authorization applies to every read, write, export, background job, file and webhook.
- Check membership and role server-side on every organization resource.
- Use CSRF protection for cookie-authenticated browser writes.
- Apply rate limits and abuse controls.
- Enforce request body and upload limits.
- Validate content types and reject ambiguous input.
- Redact secrets and personal data from logs.
- Use TLS in remote deployments.
- Use explicit CORS allowlists.
- Document scopes and data flows for every connector.
- Do not run plugin code inside API processes.

## 10. API versioning and deprecation

Use additive changes within a version. Breaking changes require a new version or documented compatibility transition. Publish OpenAPI schemas from the actual implementation and compare generated schemas during review. A documentation-only route proposal must never be shown in the UI as an active endpoint.

## 11. Existing route inventory requirement

Before implementation, inventory actual FastAPI route registrations, auth dependencies, request/response models and tenant filters. Classify each route as:
- local-only/operator,
- authenticated personal,
- authenticated organization,
- public read,
- webhook/provider,
- internal worker.

Block any route from public multi-tenant use if its ownership and authorization are unclear.
