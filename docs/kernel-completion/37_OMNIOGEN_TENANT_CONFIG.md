# OMNIOGEN Tenant-Isolated Configuration

## Purpose

The Kernel now provides a separate persistent configuration namespace for each
tenant. It is intended for bounded operational preferences and settings, not
credentials, secrets, payment instruments, legal records or arbitrary files.

## API

- `Kernel.set_tenant_config(tenant_id, key, value, actor_id="system")`
- `Kernel.get_tenant_config(tenant_id, key)`
- `Kernel.list_tenant_config(tenant_id)`
- `Kernel.delete_tenant_config(tenant_id, key, actor_id="system")`

Tenant IDs use a canonical ASCII identifier grammar. Keys are lowercase
identifiers and reject secret-related terms. Values must be finite JSON,
contain no credential-like fields or token prefixes, and remain within 8 KiB.
Each tenant is limited to 256 configuration entries.

## Isolation and persistence

The `kernel_tenant_config` table has a composite primary key
`(tenant_id, config_key)`. Every read and list operation requires an exact
tenant ID and uses a parameterized tenant predicate. There is no unscoped
list-all operation exposed by the manager. Settings survive Kernel restart.

## Audit guarantees

A setting write or deletion and its audit event are committed in the same
SQLite transaction. Audit payloads contain the tenant ID and key only; the
setting value is deliberately excluded. If the transaction fails, neither
change is committed. A missing-key deletion does not create a false success
event.

## Security boundary

This manager enforces storage namespace separation inside one Kernel database.
It does not authenticate the caller or decide whether a principal may act for
the supplied tenant. The hosting API/service must first authorize the caller's
tenant membership and administrative role. It does not encrypt settings;
sensitive values are rejected and must use a separate secret manager.

## Tests

`tests/test_kernel_tenant_config.py` covers tenant isolation, restart
persistence, atomic audit behavior, invalid identifiers, secret rejection,
closed-kernel behavior and per-tenant entry limits. Source tests are not
considered passed until executed on the target environment.
