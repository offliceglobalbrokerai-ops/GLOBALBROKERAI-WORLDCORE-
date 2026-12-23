# Child workstream: 03-sandbox/sandbox-limits

Parent branch: `work/kernel-03-os-sandbox-20261223`
Child branch: `work/03-sandbox-sandbox-limits-20261223`

## Mandatory work instruction
Sandbox resource controls: harden timeout, aggregate output/input limits, pipe handling and failure reporting. Add tests; never claim process isolation from launcher configuration alone.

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
After acceptance, compare this limit work with the canonical resource-limit branch, resolve duplicated scope in a review note, and submit one non-conflicting handoff.

Do not self-start the next stage. Coordinator review and explicit authorization are required. No merge, rebase, deployment, force-push or GitHub Actions.
