# Capability & Module Permission Engine X — Part 3

## Implemented

`ModulePermissionStore` persists module capability grants in SQLite. Each grant is
bound to a module, principal, capability, and optionally one exact tenant. Grants
can have an expiry timestamp and are revoked immediately by a durable state change.

`ModulePermissionService` evaluates access with deny-by-default semantics.
A matching explicit deny overrides any matching allow. A grant for one principal
or tenant does not authorize another. Expired and revoked grants are ignored.
Malformed scope input fails closed during evaluation.

## Audit

Grant creation and revocation append records to `module_permission_audit`.
The service exposes bounded audit retrieval and grant inventory. Audit records are
application-level evidence; this is not yet a tamper-proof external audit system.

## Integration and safety boundary

This engine is separate from organization membership roles and from the existing
in-memory `CapabilityPolicy`. It does not silently elevate platform administrators.
It is an application authorization layer, not an OS sandbox, and does not make
untrusted plugin code safe to execute.

The next integration stage must connect controlled policy administration to this
service, evaluate it at module/API execution boundaries, and add route-level tests.
No public grant/revoke endpoint is exposed by this implementation.
