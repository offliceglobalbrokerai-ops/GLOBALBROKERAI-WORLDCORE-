# Kernel child clone — Authority credential storage review

**State: PREPARED — NOT STARTED.** Wait for explicit coordinator authorization.

- Repository: `offliceglobalbrokerai-ops/GLOBALBROKERAI-WORLDCORE-`
- Parent: `work/kernel-05-cryptographic-authority-20261223`
- Branch: `work/05-authority-credential-storage-20261223`

## Primary assignment
Review key storage, raw secret persistence, file permissions, backup exposure and rotation. Do not introduce a new vault or claim same-account compromise protection.

## Procedure and constraints
Inspect actual canonical source/tests first. Do not fabricate a new authority system or trust root. Implement only evidence-based changes with focused cryptographic negative tests. No GitHub Actions, merge, rebase, deployment, force-push or destructive reset. Run tests locally and record exact output. If canonical code is missing, mark BLOCKED with paths and dependencies.

## Acceptance
Verified implementation and passing focused tests, or evidence-backed BLOCKED report; exact commit and residual risks.

## Prepared follow-up (requires separate authorization)
Then prepare threat-model and migration tests for an approved secure storage design.

## Handoff
Files inspected/changed; canonical source location; evidence; tests/results; commit IDs; COMPLETE/PARTIAL/BLOCKED.
