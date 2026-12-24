# Kernel SDK, Developer Interface & Testing

> Status: architecture specification; not an implementation or production-readiness claim.

## Purpose and boundary

Publish typed APIs for registration, capabilities, events, namespaced storage, health and lifecycle hooks with semantic versions and deprecation policy. Do not expose raw database, host process or master-key handles. Provide offline-capable scaffolding, schema validation, deterministic harness, mock providers, policy simulator and compatibility checker. Require unit, property, contract, integration, security, migration, recovery and performance tests; coverage alone is insufficient. Validate plugin manifests, permissions, dependencies, signatures, budgets and compatibility. Untrusted code runs only through verified sandbox; development mode cannot disable enforcement.

This chapter extends existing kernel-completion chapters 01–05. It must integrate with identity and tenant security, module lifecycle, sandbox enforcement, durable execution, storage, audit, health and API contracts. Optional services are replaceable adapters; kernel invariants remain enforceable in local/offline mode.

## Architecture and requirements

The public SDK is a versioned façade over Kernel services. Its stable surface
must include module descriptors and lifecycle, capability requests, tenant-
scoped authorization, typed event envelopes, health snapshots and documented
execution submission/status contracts. It must not expose SQLite connections,
internal registry objects, worker process handles, host paths, signing keys or
arbitrary shell access.

Each SDK release publishes semantic version, supported Python range, typed
request/response models, error codes, capability catalogue, migration notes
and deprecation window. Schema compatibility tests must reject unknown
privileged fields and preserve backward-compatible optional fields. Tenant and
principal context comes from the authenticated host integration, never from
untrusted plugin input.

The deterministic test harness must support fake clocks, temporary stores,
injected failures, bounded worker pools and explicit sandbox capability
fixtures. Unit tests cover pure logic; contract tests cover serialized SDK
types; integration tests cover store and API boundaries; security tests cover
tenant confusion, privilege escalation, malformed manifests and audit failure.
Mocks must be clearly labelled and cannot be used as evidence of OS enforcement.

The current public Python exports are listed in
`worldcore/kernel/__init__.py`. They are an evolving source API, not yet a
versioned standalone SDK distribution. A separately packaged SDK, compatibility
policy and supported-version matrix remain release requirements.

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
