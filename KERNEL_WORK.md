# Kernel workstream 02 — Tenant isolation

## Scope
Tenant isolation in persistence, task claims, API routes, organization membership, actor attribution and cross-tenant access denial.

## Required audit
- Inspect `worldcore/database.py`, `worldcore/app.py`, `worldcore/tenant_access.py` (or actual current equivalent), identity/session code and tests.
- Trace actor and tenant identity from authenticated session to every read, create, claim, run, update and result fetch.
- Prove unscoped workers cannot claim tenant tasks; tenant IDs from request bodies cannot override server-side identity.
- Check list/get/run endpoints for IDOR and existence leaks.

## Acceptance
Add tests for forged tenant IDs, non-member, viewer/member/admin boundaries, cross-tenant task IDs, missing/invalid session and global-worker isolation. Run tests and report evidence.

## Boundaries
No GitHub Actions. No deploy, force-push or merge. Never use client-supplied actor identity as authority.

## Prepared next stage — after primary work is accepted
After tenant substreams are accepted, reconcile actor-to-tenant identity, ownership, storage and API boundaries into one authorization matrix; add cross-tenant integration tests.

This stage is prepared only. It requires coordinator review and explicit authorization; do not self-start, merge, rebase or deploy.
