# Offline Kernel License Issuer and Signing-Key Custody

Status: **IMPLEMENTED_UNVERIFIED**. This operator-side tool is not a license
management service and does not make the product commercially licensable by
itself.

## Components

- Customer runtime: `worldcore/kernel/licensing.py` verifies Ed25519 signatures
  using configured public keys only.
- Operator utility: `tools/kernel_license_issuer.py` creates encrypted PKCS8
  Ed25519 private keys and signs license claim documents offline.
- Contract: `schemas/kernel_license_v1.schema.json`.
- Tests: `tests/test_kernel_license_issuer.py` and
  `tests/test_kernel_licensing.py`.

The issuer is outside the installed `worldcore*` package discovery. It is not
included in customer runtime distributions.

## Key handling

1. Generate a distinct key identifier for each release signing key.
2. Run `python tools/kernel_license_issuer.py generate-key --private-key
   /secure/offline/kernel-release.pem --key-id release-2026 --public-manifest
   ./kernel-release-public.json`.
3. Supply a passphrase of at least 16 characters at the interactive prompt.
4. Keep the encrypted private key and passphrase in separate controlled
   locations. The private key file is created with mode 0600 on POSIX.
5. Distribute only the public-key manifest to customer installations.
6. Issue licenses from a reviewed claims JSON file using the `issue` command.
   Existing key and output files are never overwritten.
7. Back up signing keys under an independently controlled offline key-custody
   procedure. Never commit private keys, passphrases, sample production keys or
   customer license documents to source control.

The issuer refuses symlinked private-key paths and, on POSIX, refuses key files
whose permissions grant group or other access. It reuses the runtime verifier
to reject malformed, expired, wrong-product or invalidly scoped claims before
writing a license envelope.

## Operational constraints

- The issuer now supports signed offline revocation snapshots through the
  `revoke` command. It still does not provide key rotation orchestration,
  license inventory, customer account management, payment integration or
  remote activation.
- Revocation is snapshot-based and offline. Use a strictly increasing sequence
  and distribute the signed snapshot to customer installations. A disconnected
  installation cannot receive immediate revocation. See
  `docs/omniogen/04_SIGNED_OFFLINE_LICENSE_REVOCATION.md`.
- A public-key manifest update and retirement policy must be designed before
  customer release. Keep old public keys only as long as required to verify
  already-issued documents.
- Offline verification cannot reliably detect system-clock rollback without
  a trusted external clock or protected monotonic state. The current verifier
  makes no anti-rollback guarantee.
- License verification does not itself enforce paid features. Every paid
  operation must independently check a verified entitlement and then apply
  normal account, tenant and capability authorization.
- The private signing key must never be embedded in the application, wheel,
  source distribution, customer control panel or public repository.

## Local checks

Run the issuer tests through `scripts/prepare_kernel_pretest.sh` or:

```bash
python -m pytest -q tests/test_kernel_licensing.py tests/test_kernel_license_issuer.py tests/test_kernel_license_revocation.py tests/test_kernel_license_revocation_runtime.py
ruff check tools/kernel_license_issuer.py tests/test_kernel_license_issuer.py worldcore/kernel/revocation.py tests/test_kernel_license_revocation.py tests/test_kernel_license_revocation_runtime.py
```

These tests are source-level checks only until executed on the named release
environment. The utility has not yet been independently security-reviewed.
