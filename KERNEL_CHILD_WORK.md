# Child workstream
Parent: `work/kernel-07-audit-checkpoints-20261223`
Branch: `work/07-audit-checkpoint-format-20261223`

## Assignment
External checkpoint format: define versioned canonical checkpoint payload, sequence/hash anchoring, signing key identity and verification format. Do not claim tamper-proof until independently stored.

## Rules
Inspect actual source first. Implement code and regression tests, not only documentation. Work only on this branch. No GitHub Actions, merge, rebase, deployment, force-push or destructive reset. Preserve fail-closed behavior. If canonical source is absent, record BLOCKED instead of inventing a replacement. Report exact commits and actual test outcomes; never claim unrun tests passed.

## Done means
Implementation exists, focused tests pass locally on a supported environment, and platform limitations are documented.

## Prepared next stage — after acceptance
After acceptance, integrate checkpoint format with operations and external signer/storage requirements; deliver versioned format and verifier evidence.

Do not start this stage automatically. Wait for coordinator review and explicit authorization. No merge, rebase, deployment, force-push or GitHub Actions.
