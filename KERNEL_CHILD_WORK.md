# Child workstream: 02-tenant/resource-boundaries

Parent branch: `work/kernel-02-tenant-isolation-20261223`
Child branch: `work/02-tenant-resource-boundaries-20261223`

## Mandatory work instruction
Tenant resource boundaries: audit every tenant-owned read/write and worker claim path. Enforce resource tenant equality and add cross-tenant denial tests.

## Rules
- Work only on this child branch; do not merge or rebase other work.
- Inspect the actual source and current tests before changing anything.
- Implement source changes, not documentation-only progress, whenever the canonical implementation exists.
- Add focused regression and negative tests for every behavior changed.
- Do not use GitHub Actions.
- Do not weaken fail-closed behavior or label unverified OS controls as verified.
- Do not modify credentials, production secrets, billing, legal decisions or unrelated modules.
- Record exact files/commits changed, test commands and actual outcomes. If tests cannot run, state that explicitly.
- If the required canonical source is absent, record the exact missing path and dependency as BLOCKED; do not fabricate a replacement.
- No merge, deployment, force-push or destructive reset.

## Completion criteria
A child is complete only when implementation exists, focused tests pass in a supported local environment, and limitations are documented.

## Prepared next stage — after acceptance
After acceptance, validate all resource lookups against the identity-binding workstream and deliver a cross-tenant access matrix.

Do not start this next stage automatically. Wait for coordinator review and explicit authorization. No merge, rebase, deployment, force-push or GitHub Actions.


## Coordinator review — PARTIAL
Reviewed tenant-scoped SQL in `worldcore/intelligence.py`, `worldcore/pico/store.py`, and `worldcore/plugins/tenant_store.py`. Tenant record reads, links, agent/approval/event queries, PICO observations and plugin metadata are parameterized by `tenant_id`; tenant record linking explicitly requires both record IDs to belong to the requested tenant. Existing tests `tests/test_intelligence_tenant_isolation.py`, `tests/test_intelligence_tenant_services.py`, `tests/test_pico_tenant_isolation.py`, and `tests/test_tenant_isolation.py` cover cross-tenant denial and legacy-row isolation. No confirmed bypass in inspected methods, so no speculative source change was made. Tests were NOT executed. Run those four focused test files locally; inspect all remaining tenant API routes before COMPLETE.
