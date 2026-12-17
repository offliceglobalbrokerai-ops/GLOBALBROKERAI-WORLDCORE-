# WORLDCORE implementation readiness audit

**Review date:** 2026-12-17  
**Scope:** targeted source review of the current `main` branch: entitlement catalogue, API bootstrap, tenant access, organization access, plugin process supervisor, tenant plugin runtime policy and related deployment documentation.  
**Status:** preliminary code review; not a full security audit, runtime test, penetration test or production certification.

## Executive summary

The repository has a useful local-first foundation and several deliberate fail-closed controls. The permanent Free Core entitlement model is represented in code. Plugin package execution is deliberately disabled unless an external launcher is configured, and the launcher code explicitly disclaims being an OS sandbox.

The main risk is not that Free Core requires Premium. The larger gap is the distance between implemented building blocks and end-to-end production enforcement: tenant authorization exists as a service, but a service existing does not prove every tenant-owned route uses it; the plugin runtime policy exists, but the reviewed API bootstrap does not establish that it is connected to every plugin execution path. These must be closed before multi-tenant or plugin execution is marketed as production-ready.

## Findings

### F-01 — Free Core entitlement baseline is explicit

**Evidence:** `worldcore/entitlements.py` defines a fixed `FREE_FEATURES` tuple. `is_feature_enabled` always enables those IDs, limits Premium to known IDs in a trusted grant set, and denies unknown IDs. `feature_catalogue` states that Free does not require billing, remote licence validation or automatic paid fallback.

**Assessment:** positive control in the current entitlement module. This is a code-level property, not proof that every UI and API workflow is independent of Premium.

**Required next check:** test the full Free application with Premium environment variables absent, malformed and fully populated; verify offline startup, local AI selection, SQLite persistence and data export.

### F-02 — Tenant authorization primitives exist; complete route coverage is unverified

**Evidence:** `worldcore/tenant_access.py` resolves a user and organization through `OrganizationAccessService.require` and provides a resource tenant-ID assertion. Organization membership and role checks are implemented in `worldcore/organization_access.py`.

**Assessment:** useful primitives, but the presence of these classes alone does not demonstrate that all tenant-owned API handlers, background tasks, exports, analytics and plugin operations invoke them consistently.

**Required next check:** enumerate every route and worker touching organization-owned records; trace the authenticated identity to a server-resolved tenant context; add cross-tenant negative tests for each operation. Never trust a client-supplied organization ID without membership authorization.

### F-03 — Plugin process supervisor is not itself an OS sandbox

**Evidence:** `worldcore/plugins/sandbox.py` launches only through an operator-supplied argv launcher, uses `shell=False`, enforces a timeout and output limits, and explicitly documents that it does not provide OS isolation. `docs/PLUGIN_SANDBOX.md` says the launcher must enforce OS-level controls.

**Assessment:** safe default is plugin execution disabled when no launcher is configured. A configured executable is not automatically trustworthy or isolated.

**Required next check:** build and independently review a platform-specific launcher policy: unprivileged identity, read-only package mount, bounded scratch storage, network denied by default, syscall restrictions, CPU/memory/process limits, and cleanup. Add adversarial integration tests before enabling execution.

### F-04 — Tenant plugin runtime policy is a separate gate; end-to-end wiring is unverified

**Evidence:** `worldcore/plugins/tenant_runtime_policy.py` checks tenant declaration, declared and granted permissions, installed version, package health and sandbox availability before execution. The reviewed `worldcore/app.py` bootstrap constructs this policy and stores it on application state.

**Assessment:** construction on application state is not proof that all plugin execution routes call the policy immediately before execution. The current plugin sandbox documentation also describes the supervisor as not wired to plugin API execution.

**Required next check:** trace every plugin execution entry point and require the tenant policy at the final server-side boundary. Add tests proving that missing tenant, missing grant, wrong version, unhealthy package and absent sandbox all fail closed.

### F-05 — Organization invitation and audit primitives exist; operational controls need review

**Evidence:** `worldcore/organization_access.py` stores invitation token hashes, applies invitation expiry, checks invited email, limits invitation roles and records organization audit events.

**Assessment:** positive foundations. The reviewed slice does not establish rate limits for invitation creation, notification delivery, invitation revocation, complete audit immutability/retention, or end-to-end identity binding for every organization route.

**Required next check:** test invitation replay, expiry, email mismatch, concurrent acceptance, role escalation, owner protection, invitation abuse limits and audit coverage. Ensure invitation tokens are delivered only through a verified channel and never logged.

### F-06 — Deployment documentation describes a local-first security boundary

**Evidence:** `docs/DEPLOYMENT_CONFIGURATION.md` documents loopback defaults, strong tokens for deliberate remote exposure, a read-only token and TLS/network controls.

**Assessment:** documentation is useful but does not establish that production deployment has TLS, secret management, backups, restore drills, monitoring or network restrictions configured.

**Required next check:** create a deployment acceptance checklist and verify the actual deployment environment before exposing the service publicly.

## Release gates before production claims

- [ ] Run the complete backend test suite and Ruff; record exact commands and results.
- [ ] Build the frontend in production mode.
- [ ] Verify Free Core on a clean offline installation and on an existing SQLite database.
- [ ] Verify data export and restore without any Premium grant.
- [ ] Produce a route-by-route tenant isolation matrix with cross-tenant denial tests.
- [ ] Trace every plugin execution path through tenant authorization and an independently reviewed OS sandbox.
- [ ] Test authentication, rate limiting, invitation lifecycle, token rotation and audit coverage.
- [ ] Review privacy, data retention, external provider consent and cost controls.
- [ ] Verify TLS, secrets, backups, restore, monitoring and incident response in the target environment.

## Change safety

This audit adds documentation only. It does not change application runtime, entitlement IDs, database schema, API behavior, provider routing, plugin execution or deployment configuration. It does not certify the system as secure or production-ready. All findings above are bounded to the files reviewed and require further verification.
