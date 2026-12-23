# Child workstream: 01-worker/lease-heartbeat

Parent branch: `work/kernel-01-worker-lifecycle-20261223`
Child branch: `work/01-worker-lease-heartbeat-20261223`

## Mandatory work instruction
Lease lifecycle: inspect worker claim/heartbeat/complete/fail transitions; implement race-safe lease ownership and lost-lease behavior. Add tests for renewal, expiry, duplicate completion, stale recovery, and tenant ownership.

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