# OMEGA-OMNISHIELD-GENESIS

## Delivery status

This is an actively developed security control-plane foundation, not a certified production security system. It now includes deterministic policy assessment, Ed25519-signed multi-domain approvals, SQLite capability revocation, a hash-chained local audit log, a mechanism registry and a Termux-focused test runner. Kernel-level non-bypassable enforcement, independently operated authorities, remote checkpoint anchoring, isolated shadow execution and the full 100-mechanism catalogue remain release gates.

## Leadership model

OMEGA is the single central security director. Specialist agents report through OMEGA for task assignment, prioritization, incident coordination, policy evaluation requests and system-wide security status. This is a clear operational chain of command, not unrestricted technical sovereignty.

OMEGA cannot grant itself capabilities, alter the security constitution, change root-of-trust material, bypass enforcement, approve its own releases or directly execute privileged operations. Human ownership and independently operated approval authorities retain their defined powers. The deterministic enforcement point must guard the actual protected resource; a Python library check alone is not proof of non-bypassability.

## 15+ year design requirement

The system targets at least 15 years of maintainability, not a guarantee of uninterrupted service. Stable versioned contracts, replaceable AI models, storage/runtime adapters, cryptographic agility, exportable evidence, migration plans and backward-compatibility windows are mandatory. No model vendor, cloud provider, database or hosting environment may be a permanent trust dependency.

## Implemented modules

- contracts.py: principal, capability, operation and decision contracts.
- policy.py: deterministic deny-by-default policy assessment and optional revocation check.
- authority.py: Ed25519-signed votes bound to a specific change digest, expiry and nonce; distinct-domain quorum.
- audit.py: append-only JSONL hash chain, verification and checkpoint export.
- revocation.py: SQLite-backed capability revocation registry.
- composition.py: auditable mechanism registry with dependency checks. Registration is not activation.
- runtime.py: OMEGA director surface; observation and proposal only, no privileged execution.

## Security invariants

1. Deny by default when no current capability matches.
2. Capability is subject-, action-, resource- and time-scoped.
3. Revoked capabilities cannot authorize operations.
4. Protected operations always require independent approval; a capability alone cannot authorize them.
5. OMEGA proposes but cannot self-approve or deploy.
6. Approval quorum requires distinct trust domains and cryptographic signatures; a valid denial fails closed.
7. Model output, memory, imported documents and plugin metadata are untrusted data.
8. The actual enforcement point must guard every path to the protected resource.
9. Audit checkpoints must be independently anchored for protection against full-file replacement.
10. A failed or unavailable policy authority must fail closed for protected operations.

## G50 measurement

For metrics where higher is better, relative improvement is (candidate - baseline) / baseline. For metrics where lower is better, improvement is (baseline - candidate) / baseline. Baselines must be fair, current, documented and independently reproducible. Ceiling/floor metrics use absolute safety gates and are marked NOT_COMPARABLE to relative +50% where appropriate. Report confidence intervals, false positives, hardware, versions, threat model, dataset provenance and failed runs. No aggregate score may conceal a critical regression. G50 remains G50_NOT_PROVEN until independent results exist.

## Termux test runner

Run bash scripts/termux_omega_test.sh from the repository root. See docs/TERMUX_OMEGA_TESTING.md. This targeted suite is separate from the complete repository suite and does not claim Android kernel isolation.

## Remaining production gates

1. Bind policy enforcement to real file/process/network/database operations and prove no bypass paths.
2. Provision independent authority identities and protected key storage with rotation/revocation.
3. Add external signed audit checkpointing and recovery verification.
4. Add agent identity, task leases, delegation limits, cancellation and cross-agent audit.
5. Add isolated disposable shadow execution and adversarial test corpus.
6. Add migration/restore/crypto-agility tests and multi-platform compatibility.
7. Build reproducible G50 benchmark harness and independent verification process.
