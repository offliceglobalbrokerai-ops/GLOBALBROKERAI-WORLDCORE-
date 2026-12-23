# Kernel child clone — Kernel dependency and supply-chain review

**State: PREPARED — NOT STARTED.** Wait for explicit coordinator authorization.

- Repository: `offliceglobalbrokerai-ops/GLOBALBROKERAI-WORLDCORE-`
- Parent: `work/kernel-08-kernel-integration-tests-20261223`
- Branch: `work/09-integration-dependency-hardening-20261223`

## Primary assignment
Review runtime/test dependencies, version constraints, optional imports, unsafe transitive dependencies and reproducible local installation. Do not add cloud or paid dependencies.

## Procedure
Inspect source and tests first. Make only evidence-based changes. Preserve local-first operation and kernel authority boundaries. No GitHub Actions, merge, rebase, deployment, force-push or destructive reset. Run tests locally and record exact output. Do not claim features or guarantees not proven by code and tests.

## Acceptance
Documentation or implementation matches actual source, focused checks pass locally, and limitations are explicit.

## Prepared follow-up (requires separate authorization)
Then add dependency compatibility checks and a documented update procedure.

## Handoff
Files inspected/changed; evidence; tests/results; commit IDs; remaining gaps; COMPLETE/PARTIAL/BLOCKED.
