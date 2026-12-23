# Kernel workstream 06 — OMEGA quorum and nonce

## Scope
Approval quorum integrity, operationally independent authority domains, unique public keys, nonce lifecycle, staged/batch semantics and replay protection.

## Required audit
Find the current implementation; do not assume an old path still exists. Review `ApprovalQuorum` and related authority/signature code. Verify the same key cannot vote as two domains, incomplete quorum does not irreversibly consume a vote unless the contract explicitly requires it, and nonce state survives recovery safely.

## Acceptance
Add tests for duplicate public keys under different IDs/domains, replay, partial approvals, expiry, rotation, revocation, concurrent finalization and stale database restore. Specify batch vs staged approval semantics explicitly.

## Boundaries
No GitHub Actions. No deploy, force-push or merge. OMEGA must not grant itself authority.