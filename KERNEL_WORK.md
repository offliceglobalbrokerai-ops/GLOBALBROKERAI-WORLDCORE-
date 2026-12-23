# Kernel workstream 05 — Cryptographic authority

## Scope
Authority and credential key lifecycle, secure storage, rotation, expiry, revocation, signature verification and issuer binding.

## Required audit
Locate actual authority/capability implementation and storage. Determine whether secrets are stored as raw key material, how backup/restore affects them, and whether issuer identity is cryptographically bound to signed claims. Inspect token audience, actor, tenant, resource, action, policy version, expiry and revocation semantics.

## Acceptance
Add negative tests for forged issuer, key reuse, expired/revoked key, wrong audience, cross-tenant capability, tampering, stale backup and unavailable verifier. Document threat model and platform limits.

## Boundaries
No GitHub Actions. No deploy, force-push or merge. Never log secrets or expose private key material.
## Initial baseline finding (2026-12-23)
The current work branch does not contain the previously reviewed `worldcore/omega/authority.py` or `worldcore/kernel/authority.py` paths. The current `worldcore/omega.py` is a lifecycle control plane and does not expose the reviewed `ApprovalQuorum` implementation. Therefore key lifecycle, issuer binding and capability-signature guarantees cannot be implemented safely against a nonexistent canonical module. This workstream is BLOCKED pending a canonical authority implementation/base being identified. Do not copy the older PR implementation without re-review; prior review identified key reuse, nonce, issuer-binding and raw-key-storage risks.


## Prepared next stage — after primary work is accepted
After authority substreams are accepted, consolidate the canonical key lifecycle, issuer verification, key independence, credential storage and revocation findings. If canonical source remains absent, produce a BLOCKED integration report; do not invent a trust root.

This stage is prepared only. It requires coordinator review and explicit authorization; do not self-start, merge, rebase or deploy.


## Coordinator progress update
Authority key lifecycle child: BLOCKED — canonical authority source files are absent; `worldcore/omega.py` has no authority-key lifecycle or ApprovalQuorum implementation. Do not fabricate a replacement. No tests run.
