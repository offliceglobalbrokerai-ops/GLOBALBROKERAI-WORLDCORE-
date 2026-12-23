# Plugin trust, publisher identity and signing

## Status

This document defines the next security milestone for WORLDCORE plugins. It is a
design and acceptance specification, not an implementation or certification.

The current repository already contains:
- declarative plugin manifests and lifecycle metadata in the kernel;
- a local ZIP package installer with archive safety checks and SHA-256 integrity
  comparison when an expected digest is supplied;
- organization-scoped plugin declarations, capability grants, package inventory
  and audit records;
- a fail-closed tenant authorization gate;
- an opt-in process supervisor contract that refuses execution when no external
  sandbox launcher is configured.

The current SHA-256 check detects a mismatch against a digest supplied by the
caller. It does **not** prove who published a package. A digest distributed
alongside an untrusted package is not a publisher signature. The process
supervisor is only a delegation interface; the configured external launcher
must enforce operating-system isolation.

## Security goals

1. Bind every published package to a stable publisher identity.
2. Verify a cryptographic signature over the exact package bytes before
   extraction or installation.
3. Make trust explicit, scoped and revocable; never infer trust from a plugin
   ID, organization membership or successful hash check.
4. Prevent replay or downgrade to a revoked publisher key or disallowed version.
5. Preserve tenant boundaries for publisher associations, installation state,
   grants and audit history.
6. Fail closed when signature metadata, trust state, key validity or verification
   dependencies are unavailable.
7. Keep package inspection and signature verification separate from code
   execution. A valid signature does not make code safe.

## Proposed publisher identity model

A publisher identity is an immutable identifier with versioned signing keys.
Each key record should include:
- publisher_id;
- key_id (unique within the publisher);
- public key in a documented canonical encoding;
- algorithm identifier (initial profile: Ed25519);
- status: pending, active, revoked or retired;
- created_at, activated_at and revoked_at timestamps;
- provenance and the actor who approved the trust change.

Private keys must remain with the publisher. WORLDCORE stores public keys only.
Key activation should require an explicit trust decision. Revocation must take
effect immediately for new installs and executions. Historical audit records
must retain the key ID used at verification time.

## Signed package envelope

The signature must cover the exact archive byte sequence, not a parsed and
re-serialized manifest. Verification must happen before archive extraction.
The signed metadata should bind at least:
- package SHA-256 digest;
- plugin_id and strict semantic version;
- publisher_id and key_id;
- manifest format/version;
- declared permissions and dependencies;
- signature algorithm and signature bytes.

The verifier must compare the signed metadata with the manifest inside the ZIP.
Any mismatch, duplicate or ambiguous metadata, unknown algorithm, malformed
key, revoked key, invalid signature or digest mismatch must reject installation.
No unsigned fallback is permitted once a deployment enables signature-required
mode.

## Trust and policy boundaries

- A tenant administrator may choose among publishers already trusted by the
  platform or explicitly trusted for that tenant; the administrator must not
  be able to silently elevate a globally revoked key.
- Tenant-local trust may narrow global trust, never override global revocation.
- A publisher identity is not an organization identity and is not an account
  login identity.
- A signature grants no runtime permissions.
- Manifest declarations and explicit tenant grants remain separate checks.
- Package health checks do not replace signature verification.
- Plugin code remains inert until a reviewed external sandbox launcher is
  configured and the runtime authorization gate approves the invocation.

## Required implementation sequence

| ID | Deliverable | Acceptance condition |
|---|---|---|
| P-001 | Publisher identity and key registry | Stable publisher/key IDs; public keys only; explicit lifecycle states |
| P-002 | Key trust and revocation | Revoked keys cannot verify new installs or runtime starts |
| P-003 | Signed package envelope | Signature binds exact archive digest and critical manifest fields |
| P-004 | Pre-extraction verification | Invalid or unsigned packages are rejected before extraction in required mode |
| P-005 | Tenant trust policy | Tenant trust cannot override platform revocation or cross tenant boundaries |
| P-006 | Audit integration | Verification outcome, publisher, key ID and digest are recorded without secrets |
| P-007 | Runtime re-verification | Installed bytes are checked before execution; modified packages fail closed |
| P-008 | Key rotation | Rotation preserves auditability and has explicit overlap/revocation rules |
| P-009 | Negative security tests | Tampering, replay, revoked key, wrong tenant, downgrade and malformed signature fail |
| P-010 | Operational documentation | Key custody, backup, revocation and incident response are documented |

## Mandatory negative tests

- one-byte archive modification after signing;
- valid signature paired with a different plugin manifest;
- unknown publisher or key ID;
- revoked and retired keys;
- wrong signature algorithm or malformed public key;
- signature copied from another plugin or version;
- replay of a previously signed but disallowed older version;
- tenant A attempting to use tenant B's private trust configuration;
- package modification after installation and before runtime invocation;
- signature verifier unavailable or trust registry unreadable.

Every negative case must fail closed. Tests must also prove that no package code
is imported or executed during signature verification or installation.

## Rollout and compatibility

The first implementation should be opt-in for existing local development
installations, with an explicit operator-controlled signature-required setting.
Production and marketplace distribution must enable signature-required mode.
There must be no silent downgrade from required mode to digest-only mode.
Existing unsigned packages may remain stored as inert legacy data, but must not
be newly installed or executed in a deployment that requires signatures.

## Non-goals

This milestone does not certify publisher identity, guarantee that signed code
is benign, provide an operating-system sandbox, approve legal compliance, or
prove production readiness for global scale. Those require independent
operational, security and legal reviews.


## Implemented foundation (development branch)

The development branch now contains `worldcore/plugins/publisher_trust.py`
with a SQLite publisher registry, public-key-only storage, pending/active/revoked
key states, explicit activation, revocation, audit records and Ed25519 verification
over the exact supplied package bytes. The implementation uses the
`cryptography` package dependency.

Tests have been added in `tests/test_plugin_publisher_trust.py` for explicit
activation, exact-byte tamper rejection, revoked-key rejection, invalid keys and
in-memory persistence. They have **not** been executed as part of this GitHub
write operation.

Important integration gap: this registry is not yet connected to
`TenantPluginPackageManager.install`. Existing package installation therefore
still relies on its current SHA-256 integrity flow and does not yet enforce
publisher signatures. The next step is to require a verified publisher/key
identity at installation time under an explicit signature-required policy,
then add runtime re-verification before execution.


## Installer integration (development branch)

`TenantPluginPackageManager` now accepts an optional
`PublisherTrustRegistry` and an explicit `signature_required` policy.
When signature-required mode is enabled, installation rejects missing signature
metadata and verifies the Ed25519 signature over the exact ZIP bytes before
creating the temporary archive or invoking the package extractor. Verified
publisher and key IDs, plus a verification flag, are persisted with the
tenant-scoped package record. Existing installations remain backward compatible
when signature-required mode is disabled.

The tenant package tests now include signed installation, missing-signature
rejection and tampered-byte rejection. These tests are written but have not
been executed. This integration is a library-level opt-in: production API
configuration and operator-managed trust administration are not yet wired.
Installed-package runtime re-verification and sandbox enforcement also remain
outstanding.


## Runtime re-verification (development branch)

The tenant package manager now retains the original signed ZIP archive in
tenant-scoped storage and stores its archive digest, publisher/key identity,
signature and a deterministic digest of the extracted installation tree.
`verify_for_runtime` rechecks that the retained archive is present and
unchanged, asks the trust registry to verify the signature again (therefore a
revoked key fails closed), and compares the extracted tree against its recorded
digest. The tenant runtime authorization policy invokes this verifier directly
before it delegates execution to the configured external sandbox supervisor.

Tests have been added for revoked keys, modified installed files and modified
retained archives. They have not been executed. This is integrity verification
at the policy boundary, not a substitute for OS-level sandbox isolation,
immutable storage, race-free file handles or a full runtime threat review.


## Pre-execution trust gate hardening — 2026-12-23

The runtime verifier now preserves publisher revocation for every package that was installed with a verified signature, even when the operator's current signature-required setting is disabled. A signed installation cannot silently fall back to digest-only runtime checks. Runtime verification requires the recorded publisher, key ID, signature and trust registry, then re-verifies the retained archive and extracted tree. Malformed Ed25519 signatures are rejected unless their decoded length is exactly 64 bytes.

The API package-installation and execution routes require an authenticated organization administrator/member and derive tenant and actor identities from the authenticated account. Runtime preparation checks the tenant's installed package record, explicit capability grant, package health, signature/integrity state, canonical install path and contained relative entrypoint before submitting work to the kernel gateway.

This chapter remains NOT VERIFIED until focused tests are executed and a real reviewed launcher is exercised on Linux. Hash verification immediately before launch does not eliminate all filesystem TOCTOU races; production launchers must use an immutable/read-only package view and enforce OS isolation.
