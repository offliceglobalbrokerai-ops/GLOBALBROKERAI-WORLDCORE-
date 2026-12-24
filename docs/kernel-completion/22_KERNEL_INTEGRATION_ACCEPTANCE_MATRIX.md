# Kernel Completion – Integration & Acceptance Matrix

> Status: architecture specification; not an implementation or production-readiness claim.

## Purpose and boundary

Map every requirement in chapters 01–21 to implementation paths, owner, test IDs, evidence, risk and status: NOT_IMPLEMENTED, IMPLEMENTED_UNVERIFIED, TESTED, ACCEPTED or BLOCKED. Documentation and mocks are not implementation; unit tests do not replace security or integration evidence. Require unit, contract, integration, concurrency, fault-injection, security, migration, recovery, performance and supported-platform tests. Prove tenant isolation, consent revocation across AI/sync, plugin sandboxing, crash-safe idempotency, audit tamper detection, signed upgrades and rollback. Include offline-only, no-cloud, no-billing and no-external-AI scenarios. Record exact commit, environment, commands, exit codes, test counts and skipped tests. Critical controls must be ACCEPTED before production-ready status.

This chapter extends existing kernel-completion chapters 01–05. It must integrate with identity and tenant security, module lifecycle, sandbox enforcement, durable execution, storage, audit, health and API contracts. Optional services are replaceable adapters; kernel invariants remain enforceable in local/offline mode.

## Architecture and requirements

Maintain one row per requirement from chapters 01–21 with these fields:
requirement ID, customer-visible capability, source owner, enforcement point,
test file/test name, evidence artifact, supported platform, risk, status,
known limitation and approving reviewer.

Allowed statuses are NOT_IMPLEMENTED, IMPLEMENTED_UNVERIFIED, TESTED, ACCEPTED
and BLOCKED. A source file or authored test is IMPLEMENTED_UNVERIFIED. TESTED
requires a recorded command and successful exit on a named environment.
ACCEPTED additionally requires review of the security boundary and evidence.
A skip is never a pass. A test on Termux cannot accept Linux-only sandbox
enforcement; a unit test cannot accept a process-isolation claim.

Acceptance is split into independent gates: local metadata/governance core,
authenticated API and tenant boundaries, durable execution/recovery, Linux
sandbox enforcement, install/upgrade/rollback, customer panel, commercial
license verification/enforcement, and legal/distribution review. The overall
product cannot inherit the strongest subcomponent status: its release status
is the lowest status among mandatory gates.

The current detailed licensing and evidence gaps are tracked in
[32_KERNEL_LICENSE_READINESS_MATRIX.md](32_KERNEL_LICENSE_READINESS_MATRIX.md).
Record exact commit SHA, OS/kernel/device, Python and Node versions, dependency
origins, commands, exit codes, pass/fail/skip counts and retained output.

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
