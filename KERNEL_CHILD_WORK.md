# Child workstream
Parent: `work/kernel-06-omega-quorum-nonce-20261223`
Branch: `work/06-quorum-key-independence-20261223`

## Assignment
Approval quorum: locate canonical quorum code first. Prevent duplicate public keys across nominally separate domains and test operational independence. Do not copy unreviewed historical implementation.

## Rules
Inspect actual source first. Implement code and regression tests, not only documentation. Work only on this branch. No GitHub Actions, merge, rebase, deployment, force-push or destructive reset. Preserve fail-closed behavior. If canonical source is absent, record BLOCKED instead of inventing a replacement. Report exact commits and actual test outcomes; never claim unrun tests passed.

## Done means
Implementation exists, focused tests pass locally on a supported environment, and platform limitations are documented.

## Prepared next stage — after acceptance
After acceptance, combine key uniqueness and operational domain independence findings into a quorum threat-model review; report BLOCKED if canonical source is missing.

Do not start this stage automatically. Wait for coordinator review and explicit authorization. No merge, rebase, deployment, force-push or GitHub Actions.


## Coordinator review — BLOCKED
Coordinator source inspection: the expected canonical files `worldcore/omega/authority.py`, `worldcore/kernel/authority.py`, and `worldcore/omega_authority.py` are absent on this branch. `worldcore/omega.py` contains the lifecycle control plane but no `ApprovalQuorum`, nonce handling or authority-key lifecycle implementation. This workstream is BLOCKED pending identification of an authoritative source revision or approval of a new architecture. No replacement authority/quorum code was fabricated. Tests were not run because the implementation source is absent.
