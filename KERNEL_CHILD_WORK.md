# Child workstream: 02-tenant/identity-binding

Parent branch: `work/kernel-02-tenant-isolation-20261223`
Child branch: `work/02-tenant-identity-binding-20261223`

## Mandatory work instruction
Actor binding: trace authenticated identity from API session to tenant task submission and capability checks. Reject caller-supplied actor/tenant spoofing; add negative API tests.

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
After acceptance, run cross-tenant negative tests against the resource-boundary workstream and submit a unified actor/tenant identity handoff.

Do not start this next stage automatically. Wait for coordinator review and explicit authorization. No merge, rebase, deployment, force-push or GitHub Actions.
