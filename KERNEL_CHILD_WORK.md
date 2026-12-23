# Child workstream: 05-authority/key-lifecycle

Parent branch: `work/kernel-05-cryptographic-authority-20261223`
Child branch: `work/05-authority-key-lifecycle-20261223`

## Mandatory work instruction
Authority key lifecycle: locate canonical authority code first. If absent, document blocker; do not invent a parallel authority system. Review key generation, storage, rotation, expiry and revocation.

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
After acceptance, integrate key lifecycle, issuer proof and public-key uniqueness findings into one reviewed authority lifecycle report; do not create a new trust root.

Do not start this stage automatically. Wait for coordinator review and explicit authorization. No merge, rebase, deployment, force-push or GitHub Actions.


## Coordinator review — BLOCKED
Coordinator source inspection: the expected canonical files `worldcore/omega/authority.py`, `worldcore/kernel/authority.py`, and `worldcore/omega_authority.py` are absent on this branch. `worldcore/omega.py` contains the lifecycle control plane but no `ApprovalQuorum`, nonce handling or authority-key lifecycle implementation. This workstream is BLOCKED pending identification of an authoritative source revision or approval of a new architecture. No replacement authority/quorum code was fabricated. Tests were not run because the implementation source is absent.
