# Kernel child clone — Audit privacy and secret redaction

**State: PREPARED — NOT STARTED.** Wait for explicit coordinator authorization.

- Repository: `offliceglobalbrokerai-ops/GLOBALBROKERAI-WORLDCORE-`
- Parent: `work/kernel-07-audit-checkpoints-20261223`
- Branch: `work/07-audit-privacy-redaction-20261223`

## Primary assignment
Inspect event fields for credentials, tokens, prompts and tenant-private content. Redact secrets without removing actor/action evidence needed for accountability.

## Procedure
Inspect source/tests first. Implement evidence-based changes with focused tests. Keep secret data out of audit records while retaining accountability. Do not claim anti-rollback or off-host tamper resistance without an independent trust anchor. No GitHub Actions, merge, rebase, deployment, force-push or destructive reset. Run tests locally and record exact output.

## Acceptance
Implementation plus passing focused tests, or evidence-backed BLOCKED report; exact commit and limitations.

## Prepared follow-up (requires separate authorization)
Then add audit completeness and negative secret-leakage tests.

## Handoff
Files inspected/changed; evidence; tests/results; commit IDs; risks; COMPLETE/PARTIAL/BLOCKED.
