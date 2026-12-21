# Free Core test readiness

Status: implementation fixes and regression tests committed; runtime verification NOT RUN.

Branch: `security/p0-hardening-20261221`

## Confirmed defects addressed

### TaskStore local-scope isolation
The local scope (`tenant_id=None`) now means SQL `tenant_id IS NULL` for task listing, lookup, claiming, and completion. Explicit organization scopes continue to use an exact tenant ID predicate. Claim and state-transition writes repeat the scope predicate so a task cannot be moved across scopes between selection and update.

### Task worker scope propagation
The worker accepts an optional tenant ID, claims only within that scope, and uses the claimed task's tenant ID for terminal state updates. Organization task execution passes the authorized organization ID to the worker. Local worker invocations remain restricted to unassigned local tasks.

### PICO local-scope isolation
Local observation reads, metric aggregation, and deletion now filter to `tenant_id IS NULL`. Organization-scoped operations continue to filter by the requested tenant ID.

## Regression coverage added

- `tests/test_database.py`: local Free Core task list/read/claim/completion cannot access tenant-owned tasks; local queue claims only unassigned tasks.
- `tests/test_pico_tenant_isolation.py`: local PICO reads, aggregates, and deletes only unassigned observations while preserving organization observations.
- `tests/test_ai_worker_tenant_scope.py`: worker execution cannot claim a tenant task from local scope and completes tenant tasks only in the matching tenant scope.

## Required local verification

Run from the repository root with Python 3.11+ and the development dependencies installed:

```bash
python -m compileall -q worldcore tests
python -m pytest -q tests/test_database.py tests/test_pico_tenant_isolation.py tests/test_ai_worker_tenant_scope.py tests/test_tenant_isolation.py
python -m pytest -q
python -m ruff check .
bash -n scripts/termux/install.sh scripts/termux/start.sh
```

Then run the repository's offline verification gate:

```bash
bash scripts/validate_offline.sh
```

The verification runner must report each check separately. Missing tools or skipped frontend builds are NOT RUN, not PASS. Do not enable GitHub Actions for this work.

## Outstanding gates before Free Core acceptance

1. Execute the focused regression tests and full test suite locally.
2. Fix every failing test without weakening authorization or tenant boundaries.
3. Run Ruff and Python compilation.
4. Build the frontend if its dependencies are installed.
5. Verify offline operation with no Ollama process available; the core must remain usable without AI inference.
6. Verify existing local SQLite records remain accessible and tenant-owned records remain invisible to local scope.
7. Perform a clean install and backup/restore test.
8. Complete a manual review of account/session, plugin, export, backup, and file ownership boundaries.

## Execution evidence

No tests were executed by this change. A local Git clone was attempted but the execution environment could not resolve github.com. No GitHub Actions, merge, deployment, or production database operation was performed.

A passing test suite is necessary but does not constitute a security certification or prove production readiness.
