# Child workstream: 04-revocation/process-tree

Parent branch: `work/kernel-04-revocation-process-tree-20261223`
Child branch: `work/04-revocation-process-tree-20261223`

## Mandatory work instruction
Process tree lifecycle: inspect spawn/session/group handling and implement reliable descendant termination with explicit failure state. Add tests with descendants holding inherited pipes.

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
After acceptance, compare the implementation and evidence with process-tree termination and deliver one end-to-end revocation test handoff.

Do not start this stage automatically. Wait for coordinator review and explicit authorization. No merge, rebase, deployment, force-push or GitHub Actions.
