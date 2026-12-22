# Restarted full-system audit — 2026-12-22

## Purpose

Restart the review from the system boundary, not from the previous audit's list of fixes. The target is a demonstrably secure, stable, recoverable and test-ready local-first core. This document is a work log, not a certification.

## Non-negotiable change controls

- Work only on `integration/worldcore-unification-20261222`.
- Do not modify `main`, merge branches, merge PRs, or force-update refs.
- Do not create, enable, dispatch, or rerun GitHub Actions.
- Fetch the current file and blob SHA before every edit; verify every write by fetching it again.
- Do not mark a component healthy or test-ready without executed tests and recorded output.
- Preserve local-first operation and do not introduce mandatory paid services.

## Review sequence and acceptance gates

| Phase | Scope | Acceptance gate |
|---|---|---|
| 0 | Repository, branch, dependency and build baseline | Exact branch/commit recorded; install metadata and dependency policy reviewed; no hidden workflow activation |
| 1 | Process startup, configuration, secrets, network binding | Safe defaults; invalid production configuration fails closed; no secret exposure |
| 2 | Identity, sessions, password reset, rate limits, roles | Authentication and authorization tests cover positive, negative, expired, revoked and concurrent cases |
| 3 | API route inventory and tenant isolation | Every route has an explicit public/service/account/tenant access class; cross-tenant access is denied |
| 4 | Kernel registry, capabilities, resources, events and audit | Capability checks are deny-by-default; integrity checks detect tampering and corruption; limitations are explicit |
| 5 | Plugin intake, ZIP parsing, signatures, storage and sandbox | Malicious archives rejected; package identity/integrity verified; no execution without verified external isolation |
| 6 | Persistence, migrations, concurrency and recovery | Migrations are repeatable and non-destructive; transaction, crash and lease recovery tests pass |
| 7 | AI orchestration, workers and external providers | No silent provider fallback; bounded execution; secrets and user data are protected |
| 8 | Business, commerce, jurisdiction and personal data modules | Tenant and role boundaries verified; no unsupported legal/tax/payment claims |
| 9 | API/UI integration, packaging and deployment | Clean install, upgrade, backup/restore and offline/local-first smoke tests pass |
| 10 | Final verification | Full test suite and static checks run in a declared environment; unresolved risks listed; no false green status |

## Baseline observations rechecked on the integration branch

- Python package metadata: Python `>=3.11`; FastAPI, Uvicorn, cryptography and jsonschema have bounded major-version ranges; the project does not currently pin a reproducible full dependency set.
- API composition: `worldcore/app.py` combines middleware, service construction and a large route surface; route-by-route authorization inventory remains required.
- Authentication throttling: `AuthRateLimiter` is process-local. It does not provide a shared limit across multiple server processes or hosts.
- Kernel resource accounting and worker dispatch are process-local. They are admission/accounting controls, not global distributed quotas or OS isolation.
- Plugin execution is fail-closed when no external sandbox launcher is configured. A configured launcher is not proof that filesystem, network, syscall, namespace, process-tree and resource controls are enforced.
- Kernel health checks include SQLite integrity, module dependencies, capability grants, resource-accounting limitations, execution readiness and audit-chain integrity.
- Tenant plugin packages are stored beneath a tenant-derived local directory and are re-verified before runtime. Filesystem race resistance and concurrent install/uninstall behavior still require dedicated adversarial tests.
- Existing archive-path and SQLite foreign-key regression tests have been added in earlier commits; their execution is not yet verified in this environment.

## Current status

- Branch: `integration/worldcore-unification-20261222`
- Previous integration audit history retained; this restart does not erase prior changes.
- No tests are claimed as passed by this document.
- No GitHub Actions were invoked.
- No changes were made to `main`.
- First review pass is underway; no production-readiness certification is issued.

## Finding register

| ID | Area | Finding / question | Priority | Status |
|---|---|---|---|---|
| RST-001 | Dependency reproducibility | Broad version ranges do not guarantee repeatable installs; decide on a free, locally generated lock/constraints strategy that works on supported Python versions. | High | Open |
| RST-002 | Authentication throttling | Login and recovery throttles are process-local; multi-worker deployments need a shared gateway/store or must be explicitly restricted to one process. | High | Confirmed limitation |
| RST-003 | Resource enforcement | Kernel quotas are in-memory accounting and do not enforce OS limits; multi-process deployment must remain unsupported unless shared quotas and OS controls are configured. | Critical for multi-process | Confirmed limitation |
| RST-004 | Sandbox attestation | Launcher configuration alone cannot establish effective isolation; deployment must verify the actual launcher/runtime and fail closed otherwise. | Critical for plugin execution | Confirmed limitation |
| RST-005 | Package storage concurrency | Concurrent installation, version replacement and uninstall need explicit serialization and crash-consistency tests. | High | Open |
| RST-006 | API authorization inventory | Existing middleware protects global control-plane prefixes, but each endpoint still requires classification and tenant/resource-level verification. | Critical | In progress |

## Change policy

Only confirmed defects are patched. Every security fix must include a focused regression test. Every broader refactor must preserve behavior with characterization tests. A test added but not executed is marked **pending**, never **passed**.
