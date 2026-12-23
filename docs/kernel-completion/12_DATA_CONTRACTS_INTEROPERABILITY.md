# Data Contracts & Interoperability

> Status: architecture specification; not an implementation or production-readiness claim.

## Purpose and boundary

Maintain versioned schemas with stable identifiers, units, nullability, timestamps, locale rules and provenance. Distinguish absent, unknown, redacted and empty. Each entity has one authoritative writer; other modules use APIs, events and projections. Prohibit cross-module direct database writes. Evolve additively with compatibility windows and contract tests; breaking changes require a new major version. Imports validate source, license, provenance, encoding, schema, size and malware risk; preserve lineage. Exports remain access-controlled and tenant-scoped. Migrations are resumable and reversible before irreversible transformations.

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
