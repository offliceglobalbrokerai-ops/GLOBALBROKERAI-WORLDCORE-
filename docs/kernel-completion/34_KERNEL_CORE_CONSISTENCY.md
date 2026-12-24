# Kernel Core — registry and persistence consistency

Status: rollback behavior is covered by committed regression tests; execution
evidence is pending.

## Existing lifecycle transaction boundary

The public Kernel façade serializes lifecycle operations with its re-entrant
lifecycle lock. Module metadata and the corresponding audit event are written
together by KernelStore methods using a SQLite transaction. The façade updates
the in-memory registry and capability policy around that durable operation.

The implementation has compensating in-memory rollback for failures during:

- module registration;
- module enablement;
- module disablement;
- module removal, including restoration of module-level capability grants.

Event publication happens after the database operation commits. A subscriber
exception can therefore be reported to the caller after persistence has
succeeded; it does not roll back committed database state. Event subscribers
must not be treated as part of the durable transaction.

## Added regression coverage

`tests/test_kernel_core_consistency.py` injects persistence failures and
asserts that the in-memory registry, persisted module state and grants remain
consistent after each failed lifecycle operation.

Run locally:

```bash
python -m pytest -q tests/test_kernel_core_consistency.py tests/test_kernel_registry_restore.py tests/test_kernel_runtime_read_consistency.py
python -m ruff check worldcore/kernel/runtime.py tests/test_kernel_core_consistency.py
```

These commands have not been run by this source update. No GitHub Actions
workflow was started.

## Remaining limits

This is process-local consistency under the Kernel façade lock plus SQLite
transactional persistence. It is not a distributed transaction protocol and
does not make direct access to internal collaborators safe. Multi-process
writers, event delivery guarantees, crash recovery and full tenant isolation
remain separate acceptance items.
