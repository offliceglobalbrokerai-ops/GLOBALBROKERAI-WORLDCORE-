# Kernel workstream 07 — Audit integrity and checkpoints

## Scope
Tamper-evident audit chain, external signed checkpoints, backup/restore verification, event identity and replay semantics.

## Required audit
Inspect kernel event store, migrations, audit verification and recovery paths. Determine whether an attacker controlling the same account/database can rewrite the entire chain. Review event ID idempotence and timestamp canonicalization.

## Acceptance
Add tests for payload/order/timestamp tampering, chain truncation, replay, backup rollback, checkpoint mismatch and unavailable checkpoint verifier. Define a checkpoint mechanism whose trust anchor is outside the database/account being audited.

## Boundaries
No GitHub Actions. No deploy, force-push or merge. Do not claim tamper-proof without an external trust anchor.
## Initial baseline finding (2026-12-23)
The current `KernelStore` has an internal SHA-256 audit chain, but the reviewed implementation stores the chain and its verification data in the same SQLite database. No external signed checkpoint/trust-anchor mechanism was found in the inspected source. This is tamper-evident against accidental changes, not independently tamper-proof against an attacker able to rewrite the database. External checkpoint signing and off-host retention remain unimplemented and are a release blocker.


## Prepared next stage — after primary work is accepted
After audit substreams are accepted, reconcile event-chain verification, signed checkpoint format, independent storage, restore validation and privacy into one verifiable audit evidence workflow.

This stage is prepared only. It requires coordinator review and explicit authorization; do not self-start, merge, rebase or deploy.


## Coordinator progress update
Independent audit verifier child: PARTIAL — added a read-only snapshot verifier and tamper/mismatch tests; added to local Kernel test runner. Tests not run. Internal consistency is not external tamper-proofing; independent off-host signed checkpoints remain unimplemented.
