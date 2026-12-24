# OMNIOGEN Signed Offline License Revocation

Status: **IMPLEMENTED_UNVERIFIED**. Source and tests are committed; no local test
execution, external security review, or commercial release approval is claimed.

## Behavior

- An operator distributes a signed Ed25519 revocation snapshot.
- The customer runtime verifies the signature using configured public keys only.
- Each snapshot contains the product ID, UTC issue time, monotonically increasing
  sequence number, and unique revoked license IDs.
- The Kernel persists the verified public snapshot in its local configuration
  store and records an audit event.
- Every paid-feature authorization re-checks the installed license and checks
  whether its license ID appears in the currently installed revocation snapshot.
- A revoked license fails closed with the reason license_revoked.
- A snapshot with a sequence that is not strictly newer than the installed
  sequence is rejected as stale_sequence. Revocation is cumulative: a newer
  snapshot cannot remove an ID already revoked by the currently installed one.
- The snapshot is restored and re-verified on Kernel restart.

## Customer runtime trust configuration

The API loads operator public keys from the file named by
`WORLDCORE_LICENSE_PUBLIC_KEY_MANIFEST`. The file may contain the single-key
JSON manifest created by `generate-key`, a JSON array of those manifests, or an
object with a `keys` array. The file is public verification material only; do
not place private signing keys or passphrases there. A configured key is used
for both license and revocation verification.

## Operator issuance

Create a new signed snapshot with a sequence higher than the last distributed snapshot:

```bash
python tools/kernel_license_issuer.py revoke \\
  --private-key /secure/offline/kernel-release.pem \\
  --key-id release-2026 \\
  --sequence 2 \\
  --license-id lic-customer-001 \\
  --output ./revocations-0002.json
```

The command prompts for the private-key passphrase, refuses to overwrite an
existing output file, and writes only the signed public snapshot. The private
key remains in the operator's controlled location.

## Interfaces

- KernelLicenseRevocationVerifier verifies signature, product, timestamp,
  sequence and bounded revocation claims.
- Kernel.install_license_revocations(document) validates, persists and installs
  a newer snapshot.
- KernelLicenseManager.verify_feature(...) rejects a license listed in the
  active signed snapshot.
- Schema: schemas/kernel-license-revocation-v1.schema.json.

## Security boundaries

- Revocation is offline and snapshot-based. It is not instantaneous: a device
  cannot learn about a new revocation until an updated snapshot reaches it.
- Sequence monotonicity prevents replay against the currently retained local
  state. Restoring an older full database backup can also restore an older
  sequence. Strong rollback resistance requires protected monotonic storage or
  an independently trusted online checkpoint and is not implemented here.
- Host clock rollback can affect timestamp and license-expiry checks. No
  anti-clock-rollback guarantee is claimed.
- The verifier uses public keys only. Private signing keys remain in the
  operator's controlled offline key-custody environment.
- A revocation manifest does not replace account authentication, tenant
  authorization, capability checks, payment state, or legal termination rules.
- If no revocation verifier is configured, the runtime cannot enforce revocation.
  Production packaging must provision a trusted revocation public key.

## Local verification

Run on the frozen candidate in the supported Python environment:

```bash
python -m pytest -q tests/test_kernel_license_revocation.py tests/test_kernel_license_revocation_runtime.py tests/test_kernel_licensing.py tests/test_kernel_license_entitlements.py
ruff check worldcore/kernel/revocation.py worldcore/kernel/licensing.py worldcore/kernel/runtime.py tests/test_kernel_license_revocation.py tests/test_kernel_license_revocation_runtime.py
```

These commands have **not** been run by the GitHub connector. Record raw output,
exit codes, Python and dependency versions in the release evidence bundle.
