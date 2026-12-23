# Kernel workstream 04 — Revocation and process trees

## Scope
Runtime capability revocation, race-free cancellation, process-tree termination, timeout enforcement and blocking protected actions after revocation.

## Required audit
Inspect sandbox supervisor, worker cancellation, capability checks, process-group/session handling and OS-specific termination code. Verify grandchildren cannot survive parent termination and pipes cannot hang indefinitely.

## Acceptance
Add adversarial tests for revocation during execution, process descendants, blocked stdout/stderr, timeout races, duplicate terminate calls and attempted protected action after revocation. Prove fail-closed behaviour when process-tree control is unsupported.

## Boundaries
No GitHub Actions. No deploy, force-push or merge. Avoid claiming process isolation from in-process flags.