# WORLD CORE X — Pre-Licensing Audit Baseline
Date: 2026-12-24
Branch: `feature/asia-world-core-x`
Audited commit: `5010eb4f24672ee601ff0ea24a100189fe7769a1`
Status: **INITIAL REPOSITORY REVIEW — NOT A RELEASE CERTIFICATION**

## 1. Scope and evidence boundary

This document records a repository-level inspection of the branch above. It is not a claim that source code has been executed, that tests have passed, or that a third-party security assessment has been completed. Evidence is limited to files and Git metadata read from the exact branch commit. Local Termux test results remain separate evidence and must identify their interpreter and dependency paths.

Repository inventory at this commit:
- 810 tree entries.
- 452 Python source files.
- 201 Python test files under `tests/`.
- Core source areas include kernel, auth, AI orchestration, plugin packages/runtime, tenant controls, organizations, API, database, commerce, jurisdiction and personal assistant services.

## 2. Confirmed implementation areas

The following source foundations are present:
- Kernel façade, module registry and dependency constraints: `worldcore/kernel/runtime.py`, `registry.py`.
- Kernel metadata persistence, migrations, audit/event records and execution metadata: `worldcore/kernel/store.py`.
- Tenant-scoped capability checks and execution gateway: `worldcore/kernel/runtime.py`, `worldcore/kernel/execution.py`.
- Resource accounting, worker pool, supervisor and recovery foundations: `worldcore/kernel/resources.py`, `worker_pool.py`, `supervisor.py`.
- Linux sandbox components: namespaces, seccomp, cgroups and launcher support under `worldcore/kernel/` and `worldcore/plugins/`.
- Local API entry point and loopback-first server: `worldcore/server.py`, `worldcore/app.py`.
- Termux installation and focused test scripts under `scripts/termux/`.
- Local-only validation scripts: `scripts/validate_offline.sh`, `scripts/verify_local.sh`.

Presence of code or tests is not proof of correct behavior or release acceptance.

## 3. Blocking findings for final testing and licensing

### P0 — Evidence and execution environment
- No current full-suite execution evidence is attached to this commit in this audit.
- The user's current `.venv-kernel-test` imports Pydantic 1.10.27, FastAPI 0.115.14 and HTTPX 0.29.0 from the global Termux site-packages. This does not satisfy the project's declared `pydantic>=2.6,<3` dependency and is not an isolated test environment.
- A clean supported environment must install the project and dev extra from `pyproject.toml`, then record exact interpreter, package versions, paths and command exit codes.
- Historical test counts must not be used as evidence for this commit.

### P0 — Sandbox and untrusted plugin execution
- The release/security policy requires third-party code to remain inert unless a separately reviewed external sandbox is available.
- `worldcore/kernel/health.py` explicitly reports OS isolation, CPU/memory enforcement and process-tree containment as unverified.
- Kernel completion chapter 03 states that OS enforcement and platform acceptance remain release blockers until independently tested.
- Plugin execution must remain disabled/fail-closed on platforms where the required controls cannot be demonstrated. Termux support for metadata/local core must not be presented as proof of Linux production sandbox parity.
- Required evidence includes process-tree termination, filesystem/network escape resistance, resource limits, output bounds, cancellation races and actual device/kernel tests.

### P0 — Identity, tenant isolation and authorization
- The code includes tenant-scoped grants and a tenant-aware execution gateway.
- The completion specifications require adversarial coverage across every API, store, audit, execution, cancellation, recovery and plugin boundary.
- Verify that authenticated server-side principal/tenant context is authoritative and that direct service calls cannot bypass policy. Request-body tenant IDs must never establish authority.
- Verify revocation against new and active work, and ensure audit failures fail closed for privileged operations.

### P0 — Durable execution and recovery
- Durable execution, leases, bounded worker pools and conservative recovery foundations are present.
- The documented completion gate still requires process-restart tests, concurrent store instances, lease fencing, crash injection, cancellation-before/during-spawn, reservation cleanup and proof that interrupted side effects are not blindly replayed.
- The synchronous in-process event bus is not a durable distributed event broker. The Free Core must describe and enforce its single-process/local scope accurately.

### P1 — Storage, backup, migrations and audit
- SQLite integrity, migrations, backup/restore primitives and hash-linked audit foundations are documented and implemented in part.
- Required release evidence still includes backup/restore drills, encrypted-backup option or explicit limitation, retention/rotation policy, audit-chain verification after restore, disk-full/read-only/corruption behavior and migration compatibility across supported legacy schemas.
- A hash-linked SHA-256 journal is tamper-evident under its stated threat model; it is not a digital signature or independently immutable audit service.

### P1 — Packaging and supported platforms
- `pyproject.toml` declares Python >=3.11 and runtime/dev dependencies.
- The Termux installer creates a venv and installs the project, but package build/install must be verified on each claimed platform.
- Produce reproducible wheel/source artifacts, verify package contents (including jurisdiction data), test clean install/uninstall/upgrade, and record a supported-platform matrix.
- The frontend build is a separate gate; skipped checks are not passes.
- Review installer behavior, default paths, permissions, backup-before-upgrade and rollback.

### P1 — Licensing and legal packaging
- The repository currently contains a standard MIT `LICENSE`.
- No dedicated `worldcore/licensing/` package or offline license validation engine was found in the branch inventory.
- A commercial module-license system is therefore **not implemented/verified by this audit**.
- Before licensing, define the distinction between the source-code license and commercial entitlements. Implement offline-verifiable signed license documents (proposed Ed25519), public-key-only verification in the distributed kernel, private signing key kept outside the repository, canonical schema, expiry/edition/scope rules, revocation/update policy compatible with offline use, audit events and fail-safe Free Core behavior.
- Do not put private signing keys, customer secrets or production license files in Git.
- Legal terms, ownership/provenance of dependencies and third-party data, trademarks, contributor rights and commercial contract templates require a separate legal review.

### P1 — Documentation completeness
- `docs/kernel-completion/21_RELEASE_CERTIFICATION_LONG_TERM_MAINTENANCE.md` and `22_KERNEL_INTEGRATION_ACCEPTANCE_MATRIX.md` contain an `undefined` placeholder under Architecture and requirements.
- Release and security documents refer to `worldcore-development`, while this audit targets `feature/asia-world-core-x`. Branch policy and target release branch must be reconciled before release.
- The repository's release runbook correctly states that a plan or authored test is not evidence of execution. Preserve this standard.

## 4. Required final acceptance suites

The final gate must run against one frozen commit and include:
1. Clean installation and dependency integrity.
2. Compile, lint and complete pytest suite.
3. Kernel lifecycle, permissions, health and API.
4. Auth/session/MFA/rate-limit and tenant isolation.
5. Plugin package, archive, signature/trust and fail-closed sandbox tests.
6. Execution supervisor, worker pool, concurrency, lease and recovery fault injection.
7. Database migrations, backup/restore and audit integrity.
8. API network boundary, input limits and security regression.
9. Frontend production build and local browser smoke test.
10. Secret/dependency/license inventory and SBOM.
11. Install/upgrade/rollback and supported-platform matrix.
12. Manual acceptance and threat-model review.

Every result must include exact commit SHA, OS/device, Python/Node versions, dependency versions, command, exit code, pass/fail/skip counts and retained output. A skipped gate is not a pass.

## 5. Licensing release gates

Do not issue commercial licenses until all of the following are true:
- The source-code license and product/module entitlement model are explicit and non-conflicting.
- License schema, canonical serialization, signature verification and key rotation are tested.
- The distributed verifier contains no private signing material.
- Free Core starts and remains useful without network, cloud, billing, external AI or remote license server.
- Paid module entitlements are enforced server-side and at the operation boundary, not only in the UI.
- Expiry, offline grace, clock rollback, machine/tenant scope, transfer, renewal and revocation behavior are specified and tested.
- License issuance, verification, activation and denial are auditable without leaking secrets.
- Third-party dependency licenses and data/content rights are inventoried and reviewed.
- Commercial terms, privacy notices, support commitments and refund/cancellation terms are legally reviewed.

## 6. Current disposition

**Disposition: NOT READY FOR FINAL CERTIFICATION OR COMMERCIAL LICENSING.**

This is an initial evidence-based baseline, not a declaration that all listed blockers are defects in source code. Some are missing test evidence, platform limitations, incomplete documentation or unimplemented licensing requirements. The next work must resolve them against source and tests, then rerun the complete acceptance gate on a frozen commit.

No GitHub Actions are required or authorized by this plan. Keep the approved first-run UI unchanged; changes to its functionality must not alter its approved visual design.
