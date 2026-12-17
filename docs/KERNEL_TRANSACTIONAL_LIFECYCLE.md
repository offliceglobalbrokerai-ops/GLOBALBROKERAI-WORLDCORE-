# Kernel transactional lifecycle

## Purpose

Module lifecycle changes must not leave the in-memory registry, SQLite module
record, event journal, and audit chain disagreeing when persistence fails.

## Implemented transition contract

The `Kernel.enable_module` and `Kernel.disable_module` methods now:

1. Serialize lifecycle transitions within one Kernel instance.
2. Validate the transition through the existing dependency-aware registry.
3. Persist the module state, event journal entry, and hash-chained audit entry
   in one SQLite transaction using `BEGIN IMMEDIATE`.
4. Publish the in-process event only after the SQLite transaction commits.
5. Restore the previous in-memory module state if the persistence transaction
   raises an exception.

The durable event and audit rows share the same event identifier.

## Scope and limitations

- This transaction covers enable/disable transitions only.
- Registration, unregistration, capability grants/revocations, and configuration
  changes still use their existing persistence paths and require follow-up work
  before the entire Kernel can claim transactional lifecycle consistency.
- The lock serializes operations made through one Kernel instance. It is not a
  distributed lock across multiple processes or hosts.
- SQLite durability depends on the configured filesystem and SQLite settings.
- The audit actor remains `system`; authenticated actor identity is a separate
  security improvement.
- This change does not execute plugin code and does not provide an OS-level
  sandbox.
- The regression tests added with this change have not been executed in this
  environment. A maintainer must run the project test suite before merge.

## Regression coverage added

- Successful transition persists module state, event, and audit record together.
- A simulated persistence failure restores the in-memory state on enable.
- A simulated persistence failure restores the in-memory state on disable.

## Next required work

1. Extend the same transactional pattern to registration and unregistration.
2. Make capability grants/revocations atomic with audit events.
3. Introduce authenticated actor identity at the API boundary.
4. Add multi-process concurrency tests and recovery tests.
5. Run the full test suite and static checks before merge.
