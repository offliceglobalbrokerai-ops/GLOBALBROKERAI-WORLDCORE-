# WORLD TRUST FABRIC X — Trusted Execution Pipeline

## Implemented orchestration slice

`TrustedExecutionPipeline` joins four existing boundaries in one fail-closed
flow:

1. Evaluate the immutable execution context with `ExecutionTrustGate`.
2. Call an operator-provided launcher with the approved isolation/network
   decision and require a typed PID + cgroup receipt.
3. Verify Linux process namespaces, seccomp mode, no-new-privileges, read-only
   root mount, cgroup membership and configured resource limits.
4. Bind plugin, tenant, artifact digest and decision digest into the runtime
   evidence and issue an Ed25519 attestation.

If runtime verification or attestation fails after a valid launch receipt,
the pipeline requests termination through the operator-provided stop callback.
A failure of that callback is surfaced as a separate critical error.

## Critical trust boundary and limitations

- The launcher and stop callbacks are operator-owned trusted components.
  This pipeline does not itself configure Firecracker, gVisor, namespaces,
  seccomp, firewall rules or network egress.
- A PID/cgroup receipt is not proof that the launcher applied every requested
  control. The Linux verifier checks a selected point-in-time set of Linux
  controls; it does not continuously monitor or prove application-level tenant
  separation.
- The report's plugin/tenant/artifact/decision fields bind claims into the
  signed envelope; they are control-plane assertions, not measurements read
  from the Linux kernel.
- The signing key must be protected by deployment key management (preferably
  KMS/HSM). Nonce replay protection remains the verifier's responsibility and
  must use a durable atomic shared store.
- This orchestration slice is synchronous and does not provide durable job
  recovery, distributed scheduling, or a production network policy engine.
- Independent integration testing on a Linux host with real delegated cgroup
  v2 and the selected sandbox runtime is required before production use.

## API

Construct with an `ExecutionTrustGate`, `LinuxRuntimeVerifier`,
`CgroupV2Limits`, `ExecutionAttestationSigner`, and trusted `launch` and
`stop` callbacks. Call `execute(ExecutionContext)`. Only a fully verified
runtime receives a signed envelope; all post-launch failures request
termination.

## Test coverage

Unit tests cover successful evidence binding, policy denial before launch,
runtime failure cleanup, PID mismatch and malformed launcher receipts. They
do not replace real-runtime integration or adversarial security testing.
