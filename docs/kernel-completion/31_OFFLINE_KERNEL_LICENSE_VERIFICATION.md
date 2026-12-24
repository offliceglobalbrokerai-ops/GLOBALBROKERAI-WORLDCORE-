# Kernel Offline License Verification — v1

Status: **implemented as a verification library; not yet a complete commercial
license-management or enforcement system**.

## Purpose

`worldcore.kernel.licensing.KernelLicenseVerifier` verifies a signed,
offline-readable license document for `globalbrokerai.kernel`. It uses
Ed25519 public keys supplied by the trusted deployment configuration. The
distributed verifier has no private signing key and makes no network request.

This is separate from the repository's MIT source-code license. The MIT file
continues to govern the source distribution unless separately reviewed and
changed by the rights holder. A product entitlement does not amend copyright,
trademark, third-party dependency or data rights.

## Signed envelope

The v1 envelope contains exactly three fields:

- `key_id`: identifier for one configured trusted public key.
- `payload`: the claims listed below.
- `signature`: standard Base64 Ed25519 signature over canonical UTF-8 JSON
  serialization of the payload.

Canonical serialization sorts object keys, uses compact separators, preserves
Unicode and rejects non-finite numbers. The signature is verified before
claims are trusted. Unknown envelope keys, unknown claims and malformed values
are rejected.

## Claims

Required claims: `license_id`, `product_id`, `edition`,
`issued_at`, `not_before`, `expires_at`, `customer_id`
and a unique list of feature identifiers. `tenant_id` is optional; when
present, verification requires an exact tenant match.

All times must include an explicit timezone. Validity is the half-open interval
`[not_before, expires_at)`. Issuance later than the verification time,
future validity, expiry, wrong product, unknown key, tenant mismatch and an
unlicensed requested feature fail closed with stable reason codes.

## Python API

```python
from worldcore.kernel import KernelLicenseVerifier

verifier = KernelLicenseVerifier({"release-2026": trusted_ed25519_public_key_bytes})
result = verifier.verify(
    license_document,
    tenant_id="tenant-001",
    feature="kernel.repair.planner",
)
if not result.valid:
    raise PermissionError(result.reason)
```

`LicenseVerification` exposes bounded, non-secret result fields and an
`allows(feature)` convenience check. It does not expose the signature or
trusted key material.

## Security and operational boundaries

- Never commit a private signing key, customer license, activation secret or
  production public-key trust configuration to this repository.
- Keep issuance/signing in a separately controlled offline issuer. The issuer
  is intentionally not part of this verifier package.
- Rotate public keys by distributing a reviewed key set containing current and
  still-supported prior key IDs. Remove a compromised key through a controlled
  software/configuration update.
- Free Core must continue to start and operate without a license, network,
  billing, cloud or remote licensing service.
- Do not use this verifier as a substitute for authorization. Paid feature
  entitlements must be checked at the server/service operation boundary, not
  only in a user interface.
- The verifier is stateless. It does not prevent system-clock rollback, enforce
  machine-count limits, provide online revocation, issue licenses, persist
  activations, implement offline grace periods or protect against copying a
  license file. These require separately designed and tested controls.
- A valid signature proves that a trusted key signed the claims; it does not
  prove customer identity, payment, legal ownership or contractual compliance.
- License validation must not grant module capabilities, tenant permissions or
  sandbox access by itself.

## Test coverage

`tests/test_kernel_licensing.py` covers valid signature and feature checks,
unknown signing keys, modified claims, expiration, future validity, product and
tenant scope, feature denial, malformed claims, timezone requirements,
canonical serialization and invalid key configuration.

These tests are authored source. They have not yet been executed in a clean
supported environment. This implementation is a licensing foundation, not
commercial release approval.
