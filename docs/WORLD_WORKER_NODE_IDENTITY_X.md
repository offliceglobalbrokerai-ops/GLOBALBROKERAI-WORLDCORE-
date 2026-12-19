# WORLD WORKER NODE IDENTITY X

## Implemented
- Administrator-provisioned Ed25519 public keys.
- Administrator-controlled capability and task-type allowlists.
- Short-lived random challenges signed by worker private keys.
- Atomic one-time challenge consumption in SQLite.
- Replay and expiry rejection.
- Explicit worker revocation.
- Key replacement blocked pending a dedicated rotation procedure.

## Trust boundary
Authentication proves possession of the provisioned private key. It does not
prove the host is uncompromised, the worker binary is measured, capabilities
are actually available, or sandbox/network/CPU/memory controls are enforced.
Capabilities and allowed task types are provisioning metadata, not runtime
attestation. The provisioning API itself must be restricted to an authenticated
administrator and protected by deployment access controls.

## Deployment
Use TLS for transport, protect the SQLite database and backups, provision keys
through a controlled PKI or secrets workflow, and use a shared transactional
database for multi-host production. The registry does not expose a network
server or transport protocol.
