# WORLDCORE unification — 22 December 2026

## Integration branch

`integration/worldcore-unification-20261222`

This branch is based on `security/p0-hardening-20261221`. It is an additive integration branch: source branches are not force-pushed, rewritten, or merged wholesale.

## Non-negotiable repository constraints

- Do not create, enable, dispatch, or modify GitHub Actions workflows.
- Do not add a required hosted service, paid AI provider, cloud database, or billing dependency.
- Keep local-first operation and SQLite as the default.
- Preserve the existing Free Core and deny-by-default Premium grants.
- Treat ZIP packages as untrusted data until integrity, manifest, permission, and execution gates pass.
- Do not claim production readiness without local test evidence and security review.

## Integrated components in this branch

### 1. Local Test Engine

Added:
- `worldcore/test_engine.py`
- `tests/test_test_engine_mvp.py`

The engine is import-safe and performs no network operation until `run_plan` is explicitly called. It accepts only local HTTP targets (`localhost` or `127.0.0.1`), GET cases with bounded paths, 1–8 workers, 0.1–10 second timeouts, 0–2 retries, at most 100 cases, and response bodies capped at 1 MiB. It reports per-case outcomes and PICO-style timing summaries.

The module is intentionally not exposed as a public API route and does not start automatically. It is not a browser automation engine, release attestation service, or production security certification.

### Kernel hardening follow-up

- `worldcore/kernel/__init__.py` now includes the worker-pool classes in `__all__`, with a public-import regression test in `tests/test_kernel_public_api.py`.
- The tenant plugin execution API now verifies the installed package through `TenantPluginRuntimePolicy.prepare_execution`, then routes the verified target through a bounded `KernelWorkerPool`, `ExecutionSupervisor.run_for_actor`, and `KernelExecutionGateway`. The kernel records durable execution state, tenant-scoped quota accounting, and audit events.
- Kernel execution audit events retain the authenticated account actor ID rather than attributing all executions to a generic worker identity.
- Kernel schema migration now snapshots and restores retry/dependency child rows while rebuilding the legacy execution status constraint with foreign keys enabled. Regression coverage is in `tests/test_kernel_store_migration.py`.
- Added an API regression test proving tenant plugin execution reaches the durable kernel supervisor and audit chain using a mocked sandbox; no plugin code is run by that test.
- `worldcore/kernel/store.py` now enables SQLite foreign-key enforcement on every connection before transactions begin. This makes the declared execution retry/dependency foreign keys effective rather than relying only on application-level checks.
- Added `tests/test_kernel_store_constraints.py` to verify enforcement on fresh and reopened connections.
- The new tests have been committed but have not been executed in this integration workflow. Kernel completion is therefore not yet certified; local regression, migration, concurrency, and security tests remain required.

## 2. Tenant-aware kernel execution chain

Integrated from the reviewed tenant-isolation development branch:
- Per-tenant and per-module CPU/memory accounting reservations (accounting only; not OS resource enforcement).
- A fail-closed kernel execution gateway that requires an enabled module, explicit capability grant, valid tenant identity and configured external sandbox launcher.
- Durable execution supervision with idempotency fingerprints, conservative interrupted-work recovery and explicit tenant authorization for actor-facing execution and cancellation.
- Bounded worker-pool admission, including per-tenant pending limits and actor-authorized submission.
- Application initialization for the kernel execution supervisor.

### 3. Tenant-scoped plugin execution API

Added `POST /organizations/{organization_id}/plugins/{plugin_id}/execute`. It derives the actor from the authenticated account session, requires organization membership, resolves the installed package server-side, and delegates to the tenant runtime policy. Clients cannot supply package paths or entrypoints. Missing sandbox configuration fails closed with HTTP 503; execution failures do not expose internal process output in the error response. API regression tests cover unauthenticated access, non-member access, viewer-role denial, invalid fields and missing sandbox configuration.

The API path uses the tenant plugin runtime policy and its package integrity/permission checks. The kernel execution supervisor is initialized as a separate internal service; no public generic kernel execution endpoint is exposed.

## Branch integration inventory

The following branches were identified and compared. Their histories diverge; a branch's existence does not mean its code is in the integration branch.

| Source branch | Area to review | Integration rule |
|---|---|---|
| `feature/asia-world-core-x` | Core, jurisdiction and legal-source work | Compare file-by-file; retain current security fixes |
| `feature/kernel-tenant-isolation-x` | Kernel execution, worker pool, tenant plugin execution, Business OS | Integrate in dependency order; preserve tenant checks |
| `feature/ai-personal-business-x` | AI Personal workspace and UI | Integrate UI and API together after auth and tenant tests |
| `feature/world-plugin-hub-x-stage-2` | Marketplace, earning and payment sandbox | Keep payment sandbox non-production until provider and legal reviews |
| `feature/asis-voice-x` | ASIS voice and legal data | Do not copy workflow files; review legal source metadata and consent boundaries |
| `feature/test-engine-mvp` | Local Test Engine | Initial local-only engine and unit tests copied into this branch; workflow changes excluded |
| `worldcore-development` | Broader Business OS and global platform work | Compare against the security baseline; avoid wholesale merge |
| `feature/kernel-release-assurance` | Release and quality gates | Integrate only after the local test runner is verified |
| `feature/k2-mfa-primitives` | MFA primitives | Integrate after account/session API compatibility review |
| `feature/quality-license-guard-x` | License and quality controls | Preserve Free Core; require server-side enforcement tests |

## Integration order

1. Establish a single integration baseline and record source commit SHAs.
2. Integrate kernel execution, tenant resource accounting, durable supervisor and worker pool.
3. Integrate account identity, organization access and tenant-scoped API routes.
4. Integrate plugin package store, publisher trust, integrity checks and fail-closed runtime gate.
5. Integrate PICO and Intelligence tenant data paths.
6. Integrate Business OS, workflow, projects, documents, supply and sales.
7. Integrate AI Personal X and ASIS Voice adapters behind explicit consent and authorization.
8. Integrate Plugin Hub catalogue and earning/payment sandbox without activating live payment processing.
9. Integrate jurisdiction and justice data pipelines with provenance, validity dates and quarantine.
10. Run local regression, lint, package build and security checks; document exact results.

## Validation status

- The branch creation and file commits were confirmed through GitHub.
- Test Engine and tenant execution regression tests have been added but have not been executed in this integration workflow.
- No GitHub Actions workflow was created, enabled, dispatched, or modified by this integration change.
- Selected tenant-aware kernel source files, their tests, and the tenant plugin execution route were integrated selectively; no source branch has been merged wholesale.
- OS-enforced plugin isolation, production deployment, external provider approval, payment processing, and global market readiness remain release blockers until separately implemented and verified.
