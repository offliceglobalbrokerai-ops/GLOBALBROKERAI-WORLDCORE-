# Kernel child clone — Authority public-key uniqueness

**State: PREPARED — NOT STARTED.** Wait for explicit coordinator authorization.

- Repository: `offliceglobalbrokerai-ops/GLOBALBROKERAI-WORLDCORE-`
- Parent: `work/kernel-05-cryptographic-authority-20261223`
- Branch: `work/05-authority-public-key-uniqueness-20261223`

## Primary assignment
Inspect canonical authority implementation and prove whether one public key can be registered under multiple authority IDs/domains. If implementation is absent, mark BLOCKED; do not fabricate.

## Procedure
Inspect canonical source and tests first. Implement only evidence-based corrections. Preserve fail-closed behavior; do not create a parallel authority/revocation design. No GitHub Actions, merge, rebase, deployment, force-push or destructive reset. Run tests locally and record exact output. If canonical source is absent, mark BLOCKED with exact missing paths.

## Acceptance
Verified implementation and passing focused tests, or evidence-backed BLOCKED report; exact commit and limitations.

## Prepared follow-up (requires separate authorization)
Then add duplicate-key identity and operational-domain independence tests when canonical source is available.

## Handoff
Files inspected/changed; evidence; implementation; tests/results; commit IDs; risks; COMPLETE/PARTIAL/BLOCKED.
