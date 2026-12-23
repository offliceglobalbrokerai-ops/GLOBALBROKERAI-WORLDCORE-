# Kernel child clone — Audit export and import integrity

**State: PREPARED — NOT STARTED.** Wait for explicit coordinator authorization.

- Repository: `offliceglobalbrokerai-ops/GLOBALBROKERAI-WORLDCORE-`
- Parent: `work/kernel-07-audit-checkpoints-20261223`
- Branch: `work/07-audit-export-import-20261223`

## Primary assignment
Inspect export/import serialization, ordering, schema versioning and validation. Reject malformed or incomplete evidence safely.

## Procedure
Inspect actual source and tests first. Implement test or code changes only where grounded in existing contracts. Ensure negative tests prove denial and fault paths. No GitHub Actions, merge, rebase, deployment, force-push or destructive reset. Run tests locally; record exact commands and outputs. Do not report unexecuted tests as passed.

## Acceptance
Focused tests pass locally, coverage gaps are documented, and exact commit/test evidence is supplied; otherwise PARTIAL/BLOCKED.

## Prepared follow-up (requires separate authorization)
Then add round-trip, corruption and cross-version compatibility tests.

## Handoff
Files inspected/changed; invariants covered; test commands/results; commit IDs; uncovered risks; COMPLETE/PARTIAL/BLOCKED.
