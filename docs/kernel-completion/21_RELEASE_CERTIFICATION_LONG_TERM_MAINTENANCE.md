# Release Certification & Long-Term Maintenance

> Status: architecture specification; not an implementation or production-readiness claim.

## Purpose and boundary

Release gates include reviewed source, build provenance, signatures, SBOM, license review, vulnerability disposition, migration plan, threat review and rollback evidence. Critical findings block release unless an accountable, time-limited exception is approved. Publish supported versions, security response targets, end-of-life dates, upgrade paths and platform matrix. Design replaceable adapters and portable formats for 15-year maintainability without promising unsupported dependencies forever. Schedule dependency refresh, cryptographic agility review, restore drills, compatibility checks and disaster recovery. Record commit, artifact digest, test evidence, approvals, known limitations and threat-model revision.

This chapter extends existing kernel-completion chapters 01–05. It must integrate with identity and tenant security, module lifecycle, sandbox enforcement, durable execution, storage, audit, health and API contracts. Optional services are replaceable adapters; kernel invariants remain enforceable in local/offline mode.

## Architecture and requirements

The release pipeline is a local, reproducible sequence with four distinct
artifacts: reviewed source commit, reproducible package build, signed release
manifest and retained verification evidence. No GitHub Actions, hosted build,
cloud service, billing system or remote license server is required.

Release metadata must bind the exact source commit, package filenames and
SHA-256 digests, Python/platform compatibility, dependency lock/SBOM, test
evidence, security disposition, migration notes and rollback procedure.
Release signatures use a separately controlled signing identity; private keys
never enter the repository or customer package.

The Kernel source license and commercial product entitlement are separate
controls. The repository currently carries an MIT source license. The offline
Ed25519 license verifier is documented in
[31_OFFLINE_KERNEL_LICENSE_VERIFICATION.md](31_OFFLINE_KERNEL_LICENSE_VERIFICATION.md).
It verifies claims but does not yet provide issuance, activation persistence,
clock-rollback resistance, revocation distribution, machine-count enforcement
or complete feature-boundary integration. These remain explicit release
blockers until implemented and tested.

A release candidate must pass the matrix in
[32_KERNEL_LICENSE_READINESS_MATRIX.md](32_KERNEL_LICENSE_READINESS_MATRIX.md).
No status may be promoted from IMPLEMENTED_UNVERIFIED to TESTED or ACCEPTED
without retained evidence tied to the exact candidate commit.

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
