# Local test guide — AI Orchestrator 005–008

This branch is prepared for **local** verification. No GitHub Actions workflow is used.

## Requirements

- Python 3.11 or newer
- pip
- pytest and Ruff from the project's `dev` extra

From the repository root:

```bash
python -m pip install -e ".[dev]"
bash scripts/test_ai_orchestrator_005_008.sh
```

The runner checks that Python, pytest, and Ruff are available, runs Ruff on the changed integration modules, and runs both focused test files. It exits immediately on the first failure and returns a non-zero exit code.

To run the entire repository test suite after the focused suite:

```bash
bash scripts/test_ai_orchestrator_005_008.sh --full
```

If the environment has multiple Python installations, select one explicitly:

```bash
PYTHON=python3.11 bash scripts/test_ai_orchestrator_005_008.sh
```

## What the regression suite adds

- SQLite persistence after closing and reopening the runtime.
- Event-history retrieval after restart.
- Concurrent creation under an eight-worker thread pool.
- Tenant separation under concurrent writes.
- Rejection of empty, whitespace-only, overlong, and non-string tenant identifiers.

## Important boundaries

A successful local test run verifies the covered development contracts only. It does **not** certify production readiness or authenticate tenant IDs. The current tenant ID is a namespace supplied by the caller; production multi-tenant exposure still requires a trusted identity/authorization boundary. Runtime data mutation and its audit event are not yet guaranteed to commit atomically. External plugin dispatch, tool execution, shell execution, and automatic approvals remain disabled.

Do not mark the pull request ready for merge until local tests and Ruff pass in a supported environment and the remaining security/recovery review is completed.
