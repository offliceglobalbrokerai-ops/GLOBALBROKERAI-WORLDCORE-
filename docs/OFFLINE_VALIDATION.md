# Local validation without GitHub Actions

This repository can be checked on a developer machine without enabling or running
GitHub Actions. The validation script makes no GitHub API calls, does not upload
artifacts, does not deploy, and does not install dependencies automatically.

## Safety rules

- Work on `worldcore-development`; do not push directly to `main`.
- Do not add a workflow merely to run these checks.
- Do not put credentials, production databases, customer data or private keys in
  the test environment.
- Use a disposable local SQLite database and test fixtures.
- Treat plugin packages as data. Do not configure
  `WORLDCORE_PLUGIN_SANDBOX_LAUNCHER` with Python, a shell, or an unreviewed
  executable. Plugin execution remains disabled unless a separately reviewed
  OS-level isolation launcher is supplied.
- A successful local test run is not a security certification or proof of
  production readiness.

## Python checks

Requires Python 3.11 or newer. From the repository root:

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e ".[dev]"
bash scripts/validate_offline.sh
```

On Windows PowerShell, activate with `.venv\\Scripts\\Activate.ps1`, then run
`python -m pip install -e ".[dev]"` and
`python -m compileall -q worldcore tests`,
`python -m pytest -q`, and `ruff check .` separately.

The script runs syntax compilation and the complete pytest suite. Ruff is run
when installed. The frontend build is run only when `frontend/node_modules`
already exists; no package installation or network access is attempted.

## Record the result

For every validation session record:
- commit SHA and branch checked;
- operating system and Python version;
- exact commands run;
- pass/fail/skip result and failing test names;
- whether frontend dependencies and Ruff were present.

Do not describe skipped checks as passed. Keep the output with the development
review notes; do not commit machine-specific logs, credentials or test databases.
