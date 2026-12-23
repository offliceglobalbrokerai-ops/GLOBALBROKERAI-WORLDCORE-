# Kernel workstream 05 — Cryptographic authority

## Scope
Authority and credential key lifecycle, secure storage, rotation, expiry, revocation, signature verification and issuer binding.

## Required audit
Locate actual authority/capability implementation and storage. Determine whether secrets are stored as raw key material, how backup/restore affects them, and whether issuer identity is cryptographically bound to signed claims. Inspect token audience, actor, tenant, resource, action, policy version, expiry and revocation semantics.

## Acceptance
Add negative tests for forged issuer, key reuse, expired/revoked key, wrong audience, cross-tenant capability, tampering, stale backup and unavailable verifier. Document threat model and platform limits.

## Boundaries
No GitHub Actions. No deploy, force-push or merge. Never log secrets or expose private key material.