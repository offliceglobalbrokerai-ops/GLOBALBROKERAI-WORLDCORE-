# Worker Runtime Test Report

## Current evidence

GitHub branch contains tests for owner isolation, API ownership, cancellation, retry/recovery, scheduler quotas and worker-pool draining.

**Execution status: NOT RUN in this environment.** GitHub source writes and a mergeable pull request do not execute Python tests.

## Required commands

```bash
python -m pytest -q
python -m ruff check worldcore tests
python -m compileall -q worldcore tests
```

Also run migration tests against copies of every previously shipped SQLite schema and concurrency tests using two independent AgentTaskStore connections to the same database file.

## Release gate

Record exact interpreter and dependency versions, command output, test counts and commit SHA. Any failing or skipped security, migration, ownership, cancellation or scheduler test blocks release. This report must be updated only with observed execution results.
