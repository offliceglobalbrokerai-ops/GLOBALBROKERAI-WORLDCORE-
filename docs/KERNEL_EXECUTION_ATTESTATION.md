# KERNEL EXECUTION ATTESTATION X

## Purpose

This layer creates a short-lived Ed25519-signed envelope binding an approved
execution policy decision to a passing point-in-time Linux runtime verification
report. It adds authenticity and replay protection to existing SHA-256
fingerprints; a digest alone is not a signature.

## Trust flow

1. The trusted control plane evaluates the execution policy.
2. A trusted runtime observer verifies the live process and produces a report.
3. The control plane signs both records in one envelope with an Ed25519 key.
4. A consumer validates the key, signature, embedded digests, validity window,
   and atomically consumes the nonce through a durable shared replay guard.

The private signing key must be held outside plugin workloads, preferably in a
KMS/HSM-backed signing service. Public keys must be distributed through an
authenticated trust configuration. Rotate keys by adding a new key ID while
retaining old public keys only for the required verification period.

## Fail-closed requirements

- Only approved decisions and verified runtime reports can be signed.
- The envelope has a bounded lifetime (at most one hour).
- Unknown keys, malformed data, tampering, expiry, and nonce replay are rejected.
- The nonce callback must atomically persist the tuple (key_id, nonce) until expiry.
  A process-local set is not sufficient for a multi-worker production service.
- The signer must only accept reports from a trusted runtime observer.

## Explicit limitations

A valid signature proves that the holder of the signing key signed the supplied
claims. It does not independently prove that the claims are true, that the
launcher enforced isolation, that the process remained unchanged after the
point-in-time report, or that tenant data was isolated. The current Linux
verifier is observational and does not itself launch or configure a sandbox.
The signer therefore belongs in a trusted control plane after independent
runtime verification; it must never be exposed to plugin code.

This module is a security building block, not a production security
certification. Production readiness still requires a KMS/HSM integration,
durable nonce storage, runtime/launcher integration, adversarial integration
tests, and independent security review.
