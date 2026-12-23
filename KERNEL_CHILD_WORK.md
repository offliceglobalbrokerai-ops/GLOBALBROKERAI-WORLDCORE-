# Kernel child clone — Security invariant test suite

**State: PREPARED — NOT STARTED.** Wait for explicit coordinator authorization.

- Repository: `offliceglobalbrokerai-ops/GLOBALBROKERAI-WORLDCORE-`
- Parent: `work/kernel-08-kernel-integration-tests-20261223`
- Branch: `work/08-test-security-invariants-20261223`

## Primary assignment
Map kernel security invariants to executable tests; cover identity, tenant, capability, audit, revocation and sandbox fail-closed paths.

## Procedure
Inspect actual source and tests first. Implement test or code changes only where grounded in existing contracts. Ensure negative tests prove denial and fault paths. No GitHub Actions, merge, rebase, deployment, force-push or destructive reset. Run tests locally; record exact commands and outputs. Do not report unexecuted tests as passed.

## Acceptance
Focused tests pass locally, coverage gaps are documented, and exact commit/test evidence is supplied; otherwise PARTIAL/BLOCKED.

## Prepared follow-up (requires separate authorization)
Then add mutation tests proving each invariant test fails when the control is deliberately bypassed in a test fixture.

## Handoff
Files inspected/changed; invariants covered; test commands/results; commit IDs; uncovered risks; COMPLETE/PARTIAL/BLOCKED.
