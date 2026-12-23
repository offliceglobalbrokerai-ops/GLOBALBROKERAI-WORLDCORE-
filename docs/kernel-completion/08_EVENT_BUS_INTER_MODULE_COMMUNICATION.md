# Event Bus & Inter-Module Communication

> Status: architecture specification; not an implementation or production-readiness claim.

## Purpose and boundary

Modules communicate through versioned contracts; cross-module database writes are prohibited. Events include event ID, tenant, producer, type, schema version, timestamps, correlation/causation IDs, classification and payload. Validate schema, size and tenant at ingress. Use transactional outbox and consumer inbox deduplication; guarantee at-least-once delivery and require idempotent consumers. Define ordering scope. Bound queues, retries, payload size and retention. Poison events go to tenant-isolated dead-letter queues; replay is authorized. Authenticate producers, authorize event types and prohibit secrets or executable payloads.

This chapter extends existing kernel-completion chapters 01–05. It must integrate with identity and tenant security, module lifecycle, sandbox enforcement, durable execution, storage, audit, health and API contracts. Optional services are replaceable adapters; kernel invariants remain enforceable in local/offline mode.

## Architecture and requirements

undefined

## Cross-cutting invariants

- Tenant identity is bound to an authenticated principal and checked at every trust boundary.
- Least privilege, deny-by-default, explicit purpose and bounded capabilities apply to every operation.
- Secrets and personal content are excluded from logs, metrics, traces, prompts, crash reports and fixtures.
- Durable transitions are atomic or recoverable; retries are idempotent and side effects are never blindly replayed.
- Cloud, billing, external AI and remote licensing are not kernel prerequisites.
- External inputs, plugins, model outputs, imported data and update artifacts are untrusted until validated.
- Security boundaries require verified enforcement, not merely configuration flags or documentation.

## Required implementation evidence

Provide typed interfaces and schemas, ownership and threat-boundary notes, persistence and migration design where relevant, failure/recovery behavior, reason codes, audit events, unit and integration tests, negative security tests and operational documentation. Public contracts require compatibility tests.

## Definition of done

Mark complete only when implementation exists on the target branch, allowed and denied paths are tested, failure injection demonstrates safe recovery, supported platforms are recorded and evidence is tied to an exact commit. Documentation, mocks, configuration flags or an unexecuted test plan do not count as enforcement. If a platform cannot enforce a required isolation or hardware feature, document the limitation and keep dependent capability disabled.
