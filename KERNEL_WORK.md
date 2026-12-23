# Kernel workstream 08 — Integration and verification

## Scope
Cross-cutting integration, kernel status/health truthfulness, configuration actor attribution, regression matrix, local test harness and evidence-based release gate.

## Required audit
Inspect `worldcore/kernel/runtime.py`, `worldcore/kernel/config.py`, `worldcore/app.py`, `run_kernel_tests.sh`, `pyproject.toml` and all relevant tests. Verify config mutation callbacks and actor IDs are consistent, status reflects health, startup/recovery fail safely and test scripts include every new suite.

## Acceptance
Run syntax/compile checks, focused Kernel/OMEGA/sandbox/worker tests and full repository suite on a supported local environment. Record exact command, Python version, counts, failures and unsupported-platform limitations. Build a cross-workstream integration checklist and reject conflicting assumptions.

## Boundaries
No GitHub Actions. No deploy, force-push or merge. A draft PR or passing focused tests is not proof the entire Kernel is complete.

## Prepared next stage — after primary work is accepted
After test substreams are accepted, run the consolidated local Kernel suite, classify every failure, verify release gates and produce a single evidence-backed completion report. Do not use GitHub Actions.

This stage is prepared only. It requires coordinator review and explicit authorization; do not self-start, merge, rebase or deploy.


## Coordinator progress update
Security-invariant test child: PARTIAL — repaired a nonexistent test path in the focused runner, added existing tenant/API security tests, and aligned task API tests with mandatory admin-token auth. Directory check confirms every focused path exists. Tests not run; local compile/focused/full suite still required.


## Coordinator source ancestry and integration gate

Compared workstream refs with GitHub compare metadata (no merge performed). `main` is `503f020238cdd2c458d348f768e51123b824e474`; sampled worker, tenant, audit, integration-baseline and PR62 branches all descend from the same common base `549d6092d4fc5216808d81d0b3f1765fe3a2fbe1`, with no branch behind `main`. Child branches are nevertheless mutually divergent: worker vs tenant is 12 commits each direction; worker vs audit is 12 commits behind / 8 ahead; audit vs source-baseline is 8 commits behind / 3 ahead. Therefore these are not interchangeable clones of one current head. Integration must use an explicit common-base merge/reconciliation and inspect file-level conflicts; do not merge or rebase until local tests are available and each child handoff is accepted. Current workstream status: worker and tenant source/test changes PARTIAL; audit verifier PARTIAL; sandbox host enforcement BLOCKED; authority/quorum BLOCKED; revocation execution contract BLOCKED. No tests were run in this session and no Actions were used.
