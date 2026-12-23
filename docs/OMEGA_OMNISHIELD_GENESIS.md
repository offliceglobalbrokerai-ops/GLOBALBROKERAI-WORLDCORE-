# OMEGA-OMNISHIELD-GENESIS

OMEGA is the central security director. Specialist agents report through its task delegation and audit chain. This is a clear operational chain of command, not unrestricted technical sovereignty.

## Implemented foundation

- Stable principal, capability, operation and decision contracts.
- Deterministic deny-by-default policy assessment and SQLite capability revocation.
- Ed25519-signed approval votes bound to a change digest, expiry and nonce; distinct trust-domain quorum; valid negative votes fail closed.
- Append-only JSONL hash-chain audit with verification and checkpoint export.
- OMEGA-controlled agent directory and least-privilege task delegation with expiry, revocation and audit events.
- Mechanism registry with dependency and duplicate checks.
- Termux-focused test runner.

## Leadership and safety boundary

OMEGA assigns work, sets priorities, coordinates incidents and maintains the system-wide security picture. It cannot grant itself capabilities, alter the security constitution, change root-of-trust material, bypass enforcement, approve its own releases or directly execute privileged operations. Human ownership and independently operated approval authorities retain their defined powers. The actual enforcement point must guard protected resources; a Python library check alone does not prove non-bypassability.

## Approval replay protection

Approval verification can use `ApprovalNonceStore`, a SQLite-backed one-time-use registry. It verifies the Ed25519 signature and exact request digest before atomically consuming the authority-scoped nonce. The SQLite primary key and write transaction prevent duplicate consumption across verifier instances sharing the same database. Expired entries are pruned during consumption.

Production configuration must pass one durable store to every verifier that participates in the same approval authority boundary:

```python
from worldcore.omega import ApprovalNonceStore, ApprovalQuorum

nonce_store = ApprovalNonceStore("/secure/state/omega-approval-nonces.sqlite3")
quorum = ApprovalQuorum(authorities, nonce_store=nonce_store)
```

The default in-memory fallback only prevents replay within one process. It is not restart-safe or multi-process safe and must not be used as a production replay boundary. The SQLite file must be protected against deletion, rollback, replacement and unauthorized writes; restoring an old database snapshot can re-enable previously consumed votes. Multi-host deployments need a shared strongly consistent store or a separately designed distributed nonce service. This implementation is a local persistent foundation, not proof of distributed replay resistance.

## 15+ year maintainability

This is a maintainability target, not a guarantee of uninterrupted service. Stable versioned contracts, replaceable AI models, storage/runtime adapters, cryptographic agility, exportable evidence, migration plans and backward-compatibility windows are mandatory. No model vendor, cloud provider, database or hosting environment may be a permanent trust dependency.

## Audit limitation

The hash chain detects edits, deletion and reordering relative to its stored chain. A privileged attacker who replaces the entire file can rebuild it. Periodic checkpoints must be signed or stored in an independent trust domain before claiming strong tamper resistance.

## Remaining production gates

1. Bind policy enforcement to real file/process/network/database operations and prove no bypass paths.
2. Provision independent authority identities and protected key storage with rotation/revocation.
3. Add external signed audit checkpointing and recovery verification.
4. Add isolated disposable shadow execution and adversarial test corpus.
5. Add migration/restore/crypto-agility tests and multi-platform compatibility.
6. Build reproducible G50 benchmark harness and independent verification process. G50 remains NOT PROVEN.
