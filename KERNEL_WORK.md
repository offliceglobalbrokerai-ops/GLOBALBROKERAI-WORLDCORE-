# Kernel workstream 04 — Revocation and process trees

## Scope
Runtime capability revocation, race-free cancellation, process-tree termination, timeout enforcement and blocking protected actions after revocation.

## Required audit
Inspect sandbox supervisor, worker cancellation, capability checks, process-group/session handling and OS-specific termination code. Verify grandchildren cannot survive parent termination and pipes cannot hang indefinitely.

## Acceptance
Add adversarial tests for revocation during execution, process descendants, blocked stdout/stderr, timeout races, duplicate terminate calls and attempted protected action after revocation. Prove fail-closed behaviour when process-tree control is unsupported.

## Boundaries
No GitHub Actions. No deploy, force-push or merge. Avoid claiming process isolation from in-process flags.

## Prepared next stage — after primary work is accepted
After revocation substreams are accepted, reconcile capability/session/plugin revocation and process-tree cleanup into one end-to-end revocation test plan; report unsupported cancellation honestly.

This stage is prepared only. It requires coordinator review and explicit authorization; do not self-start, merge, rebase or deploy.


## Coordinator progress update
Process-tree child: PARTIAL — failure to verify process-group termination is surfaced; regression test added, not run. Runtime-revocation child: BLOCKED — no revocable execution permit or active-process termination handle exists; a coordinated Kernel/OMEGA/host contract is required. No tests run.
