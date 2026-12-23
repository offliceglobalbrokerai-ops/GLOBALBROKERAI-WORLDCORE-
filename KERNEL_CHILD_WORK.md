# Child workstream
Parent: `work/kernel-05-cryptographic-authority-20261223`
Branch: `work/05-capability-issuer-binding-20261223`

## Assignment
Capability issuer: locate canonical signed-capability code first. Require cryptographic issuer verification and actor/tenant/resource/action/audience/policy-version/expiry/revocation binding. Add forged-issuer tests against real code only.

## Rules
Inspect actual source first. Implement code and regression tests, not only documentation. Work only on this branch. No GitHub Actions, merge, rebase, deployment, force-push or destructive reset. Preserve fail-closed behavior. If canonical source is absent, record BLOCKED instead of inventing a replacement. Report exact commits and actual test outcomes; never claim unrun tests passed.

## Done means
Implementation exists, focused tests pass locally on a supported environment, and platform limitations are documented.

## Prepared next stage — after acceptance
After acceptance, validate issuer binding against the canonical authority key lifecycle and add an end-to-end forged-issuer denial test if source exists.

Do not start this stage automatically. Wait for coordinator review and explicit authorization. No merge, rebase, deployment, force-push or GitHub Actions.
