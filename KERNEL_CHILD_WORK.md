# Child workstream: 01-worker/cancel-recovery

Parent branch: `work/kernel-01-worker-lifecycle-20261223`
Child branch: `work/01-worker-cancel-recovery-20261223`

## Mandatory work instruction
Cancellation and recovery: inspect task cancellation, retries, stale recovery and idempotence; implement safe transitions that never overwrite a newer claim. Add concurrency and restart tests.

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