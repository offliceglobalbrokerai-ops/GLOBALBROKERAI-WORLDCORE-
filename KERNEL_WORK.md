# Kernel workstream 06 — OMEGA quorum and nonce

## Scope
Approval quorum integrity, operationally independent authority domains, unique public keys, nonce lifecycle, staged/batch semantics and replay protection.

## Required audit
Find the current implementation; do not assume an old path still exists. Review `ApprovalQuorum` and related authority/signature code. Verify the same key cannot vote as two domains, incomplete quorum does not irreversibly consume a vote unless the contract explicitly requires it, and nonce state survives recovery safely.

## Acceptance
Add tests for duplicate public keys under different IDs/domains, replay, partial approvals, expiry, rotation, revocation, concurrent finalization and stale database restore. Specify batch vs staged approval semantics explicitly.

## Boundaries
No GitHub Actions. No deploy, force-push or merge. OMEGA must not grant itself authority.
## Initial baseline finding (2026-12-23)
The current work branch does not contain the previously reviewed `ApprovalQuorum` source path or an authority/quorum module. The current `worldcore/omega.py` is not that implementation. The prior review's duplicate-public-key and partial-quorum nonce-consumption findings remain unresolved. This workstream is BLOCKED until the canonical authority/quorum source is located and approved for integration. Do not recreate quorum logic from memory or claim nonce safety without durable-state tests.


## Prepared next stage — after primary work is accepted
After quorum substreams are accepted, reconcile nonce consumption, staged approvals, request binding, key independence and failure handling against one canonical specification. Do not implement a replacement quorum layer.

This stage is prepared only. It requires coordinator review and explicit authorization; do not self-start, merge, rebase or deploy.


## Coordinator progress update
Quorum key-independence child: BLOCKED — canonical quorum/nonce/authority implementation is absent from the inspected branch. No ApprovalQuorum or nonce source was found. Do not implement from memory. No tests run.
