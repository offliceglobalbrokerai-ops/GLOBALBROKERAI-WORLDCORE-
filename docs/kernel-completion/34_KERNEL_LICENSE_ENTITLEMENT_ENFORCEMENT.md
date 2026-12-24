# Kernel License Entitlement Enforcement

Status: **IMPLEMENTED_UNVERIFIED**. This chapter describes source behavior,
not a completed security certification or commercial release.

## Runtime integration

The Kernel constructor accepts an optional `KernelLicenseVerifier` configured
with trusted Ed25519 public keys. Without it, paid feature checks fail closed
with `license_verification_not_configured`; the local Free Core remains
available.

`Kernel.install_license(document, tenant_id=...)`:

1. Verifies the complete signed envelope, product, validity window and tenant.
2. Rejects invalid documents and records a bounded rejection reason.
3. Persists the signed public license envelope in the Kernel configuration
   store (no private signing material is stored).
4. Activates the verified entitlement manager and writes an audit event.

On restart, the signed envelope is restored from configuration. It is not
trusted merely because it was stored: every paid feature check re-verifies
the signature, expiration and requested tenant against the configured public
keys.

`Kernel.require_license_feature(feature, tenant_id=...)` is the operation
boundary for paid functionality. It checks the current license each time,
writes an authorization or denial event, and raises `PermissionError` when
the feature is absent, invalid, expired or scoped to another tenant.

## Required integration rule

A paid service or endpoint must call `require_license_feature` immediately
before performing its protected operation, after normal authentication and
tenant/capability authorization. A customer panel visibility flag is never
authorization. License entitlements do not grant account roles, tenant
capabilities, module grants or OS privileges.

The current change provides the Kernel API primitive and persistence behavior.
It does **not** yet wire every existing paid service, plugin, API route or
Control Center action to a commercial edition matrix. Those integrations
must be enumerated and tested before any paid edition is offered.

## Important limits

- Signed offline revocation snapshots are now verified, persisted and checked at
  each paid-feature boundary when a trusted revocation public key is configured.
  Updates are not immediate for disconnected devices. Restoring an older full
  database can roll back the stored sequence; protected monotonic state is still
  required for stronger rollback resistance.
- No anti-clock-rollback guarantee exists. Expiry is evaluated against the
  host system clock.
- No online activation, payment collection or customer account service exists.
- Trusted public-key provisioning and rotation policy remain release controls.
- A tenant-bound license must be checked with that exact tenant identifier.
- The verifier and the runtime entitlement integration have not yet been
  executed through pytest or independently security-reviewed.

## Tests

`tests/test_kernel_license_entitlements.py` covers installation, restart
persistence, fail-closed behavior, feature denial and tenant scope.

Run:

```bash
python -m pytest -q tests/test_kernel_licensing.py tests/test_kernel_license_issuer.py tests/test_kernel_license_entitlements.py
ruff check worldcore/kernel/licensing.py worldcore/kernel/runtime.py tests/test_kernel_license_entitlements.py
```
