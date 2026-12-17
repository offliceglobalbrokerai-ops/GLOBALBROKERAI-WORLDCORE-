# Local verification system (no GitHub Actions)

This verification runner is stored in the repository and is executed manually on a developer machine. It does not create workflows, call GitHub Actions, deploy, publish, or access production services.

## Run

From the repository root:

```bash
python scripts/verify_all.py
```

The runner writes `verification-report.json` in the repository root and returns a non-zero exit code unless every check passes.

## Checks

- Python bytecode compilation for `worldcore/` and `tests/`.
- Installed Python dependency consistency (`pip check`).
- Ruff lint over the repository.
- Full pytest suite, including security and Free Core regression tests.
- Bash syntax for the Termux install/start scripts.
- Frontend production build, when `frontend/node_modules` is already installed.

The runner does not silently install dependencies or access the network. If a tool or dependency is missing, its check is reported as `NOT RUN`, never as a pass. Install the project's development dependencies first with `python -m pip install -e ".[dev]"`. For the frontend, run `npm install --no-package-lock` inside `frontend/`, then rerun the verification.

## Free Core protection

The runner only compiles and tests the checked-out source. It does not change subscription settings, feature entitlements, databases, user data, or production configuration. The branch must be reviewed and merged separately before any code changes affect `main`.

## Important limitation

A passing local test suite is evidence for the checks that were run, not mathematical proof that every behavior works. The report lists each check separately. A skipped or unavailable check remains `NOT RUN`. The current runner does not replace a manual security review, live integration testing, or review of every source file.
