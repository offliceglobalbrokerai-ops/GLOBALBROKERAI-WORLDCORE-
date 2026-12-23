# Security Audit & Enforcement Engine X — Part 5

## Scope

This component adds a payload-free security decision journal with a SHA-256
hash chain. It records actor, tenant, module, plugin, operation, outcome,
reason code and optional execution ID. Request bodies, credentials and secrets
are deliberately excluded.

## Integrity and limitations

The journal is append-only by application contract. `verify_chain()` detects
modified, removed, reordered or inserted records in the retained chain.
A privileged operator who can rewrite the SQLite database can also recompute
the chain; this is tamper-evident, not independently immutable. Production
retention requires export to separately administered immutable storage.

## Enforcement

The kernel execution gateway writes an allow audit record after its existing
tenant-scoped capability check and before reserving resources or launching a
sandbox process. Denials are also recorded. If the audit write fails, execution
is denied. This makes audit availability a prerequisite for plugin execution.

## Integration boundaries

The gateway is the enforcement point for the kernel-managed tenant plugin
execution path. Other API handlers, background AI workers, commerce operations
and plugin code paths still require their own explicit policy enforcement.
This module does not claim universal application-wide mediation.


## Current wired boundary

The application constructs one shared audit store and injects it into
`KernelExecutionGateway`. The authenticated account ID is carried in the
execution request and included in its idempotency hash. Tenant capability
denials, central policy denials, sandbox unavailability and successful
pre-execution authorization are recorded. An allow event must be committed
before resource reservation and sandbox launch; if that write fails, the
gateway denies execution.
