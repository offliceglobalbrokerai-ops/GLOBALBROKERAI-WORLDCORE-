# Data and API Contract Standard

**ID:** META-CONTRACT-001  
**Version:** 1.0.0  
**Status:** Proposed

## 1. Contract goals

Contracts define stable boundaries between modules. They must be explicit, versioned, validated and tested. Internal Python objects or database rows are not public contracts.

## 2. Shared context fields

Where relevant, domain records and messages carry:
- `record_id` — opaque unique record identifier;
- `tenant_id` — tenant boundary;
- `workspace_id` — workspace boundary;
- `actor_id` — user, service or agent responsible;
- `correlation_id` — trace across related operations;
- `created_at` and `updated_at` — UTC timestamps;
- `schema_version` — contract version;
- `classification` — data sensitivity classification.

Not every record needs every field. Avoid copying unnecessary personal data into event envelopes.

## 3. Request envelope

```json
{
  "contract": "worldcore.request.v1",
  "request_id": "opaque-id",
  "correlation_id": "opaque-id",
  "context": {
    "tenant_id": "opaque-id",
    "workspace_id": "opaque-id",
    "actor_id": "opaque-id"
  },
  "operation": {
    "domain": "marketplace",
    "action": "search"
  },
  "input": {},
  "metadata": {
    "locale": "cs-CZ",
    "requested_at": "2026-01-01T00:00:00Z"
  }
}
```

The server derives and validates identity and authorization from trusted credentials. Client-supplied tenant or actor IDs are hints only and must never be accepted as proof of access.

## 4. Response envelope

```json
{
  "contract": "worldcore.response.v1",
  "request_id": "opaque-id",
  "correlation_id": "opaque-id",
  "status": "SUCCESS",
  "result": {},
  "errors": [],
  "metadata": {
    "schema_version": "1.0",
    "duration_ms": 0
  }
}
```

Supported statuses: SUCCESS, PARTIAL_SUCCESS, REJECTED, VALIDATION_ERROR, AUTHORIZATION_ERROR, RESOURCE_LIMIT, DEPENDENCY_UNAVAILABLE and INTERNAL_ERROR.

Do not expose secrets, stack traces, internal tokens or sensitive provider payloads in client-facing errors.

## 5. Event envelope

```json
{
  "event_id": "opaque-id",
  "event_type": "marketplace.order.created",
  "event_version": "1.0",
  "occurred_at": "2026-01-01T00:00:00Z",
  "producer": {
    "system_id": "META-001.19",
    "component_id": "opaque-id"
  },
  "context": {
    "tenant_id": "opaque-id",
    "workspace_id": "opaque-id",
    "correlation_id": "opaque-id"
  },
  "subject": {
    "type": "order",
    "id": "opaque-id"
  },
  "payload_reference": "access-controlled-reference"
}
```

Prefer a protected payload reference for sensitive content. Consumers must independently authorize access to referenced data.

## 6. Delivery and idempotency

- Every event has a stable event_id.
- Consumers persist deduplication keys for side-effecting handlers.
- Financial and external side effects require an idempotency key.
- Retries are bounded and use backoff with jitter where appropriate.
- Poison messages are isolated for inspection; never retry forever.
- Event ordering is not assumed unless explicitly guaranteed by the transport and partition key.
- Outbox/inbox patterns may be introduced when durable event delivery is implemented.

The current repository's event abstractions must be assessed before choosing a broker or claiming exactly-once delivery.

## 7. API conventions

- Prefix public HTTP routes with `/api/v1`.
- Use OpenAPI for HTTP interface documentation.
- Use JSON Schema for payload validation where useful.
- Use consistent pagination, filtering and error formats.
- Apply request-size, timeout and rate limits.
- Authenticate and authorize every protected operation.
- Keep provider credentials and secrets on the server.
- Use webhooks only with signature verification, replay protection and bounded retries.
- Use asynchronous jobs for long-running work and expose status/cancellation contracts.

## 8. Versioning

PATCH fixes defects without changing public meaning. MINOR adds backward-compatible optional behavior. MAJOR introduces breaking changes.

A breaking change requires:
- a migration guide;
- a compatibility window;
- consumer inventory;
- deprecation notice;
- rollback plan.

## 9. Data ownership

Each domain owns its authoritative records. Other domains use APIs, events or read models. Shared identity/context identifiers do not imply shared ownership of all domain data.

## 10. Contract test matrix

Test valid and invalid payloads, missing context, unauthorized tenant access, unknown schema versions, duplicate events, out-of-order events, dependency timeouts, oversized requests and error redaction. Contract tests must run locally or in an approved CI workflow; this document does not claim that they have run.
