# Child workstream: 05-authority/issuer-capability

Parent branch: `work/kernel-05-cryptographic-authority-20261223`
Child branch: `work/05-authority-issuer-capability-20261223`

## Mandatory work instruction
Capability issuer binding: locate canonical signed-capability code first. Require cryptographic issuer verification and actor/tenant/resource/action/audience/policy-version/expiry/revocation binding; add forged issuer tests only against real implementation.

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
After acceptance, reconcile issuer capability findings with key lifecycle and cryptographic verification. If canonical authority source is absent, hand off BLOCKED evidence instead of implementing a replacement.

Do not start this stage automatically. Wait for coordinator review and explicit authorization. No merge, rebase, deployment, force-push or GitHub Actions.
