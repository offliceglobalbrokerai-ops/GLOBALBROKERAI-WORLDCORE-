# Kernel workstream 07 — Audit integrity and checkpoints

## Scope
Tamper-evident audit chain, external signed checkpoints, backup/restore verification, event identity and replay semantics.

## Required audit
Inspect kernel event store, migrations, audit verification and recovery paths. Determine whether an attacker controlling the same account/database can rewrite the entire chain. Review event ID idempotence and timestamp canonicalization.

## Acceptance
Add tests for payload/order/timestamp tampering, chain truncation, replay, backup rollback, checkpoint mismatch and unavailable checkpoint verifier. Define a checkpoint mechanism whose trust anchor is outside the database/account being audited.

## Boundaries
No GitHub Actions. No deploy, force-push or merge. Do not claim tamper-proof without an external trust anchor.