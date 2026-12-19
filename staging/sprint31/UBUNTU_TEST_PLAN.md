# Sprint 31 — Ubuntu verification plan

## Purpose and status

This is a manual, local verification plan. It is not evidence that the project has already been tested on Ubuntu. The final Ubuntu run must be performed on a clean checkout of the exact candidate commit and its output archived.

The project requires Python 3.11 or newer. Ubuntu 24.04 commonly provides Python 3.12. On Ubuntu 22.04, verify that Python 3.11+ is installed; do not silently substitute the system Python 3.10.

## Constraints

- Do not use GitHub Actions or hosted CI.
- Do not install or invoke paid services.
- Do not configure remote AI providers, payment providers, cloud services or billing.
- Keep the Free Core test local. No network access should be required by the offline test cases.
- Do not run destructive migrations against a user's production database. Use a disposable test database.
- Record Ubuntu release, Python version, dependency versions, commit SHA, command, exit code and test output.

## Clean environment

From the repository root:

```bash
lsb_release -a
python3 --version
git rev-parse HEAD
python3 -m venv .venv
. .venv/bin/activate
python -m pip --version
```

Install project development dependencies only when permitted and network access is available:

```bash
python -m pip install -e ".[dev]"
python -m pip check
```

If the machine must remain offline, use an already prepared, reviewed wheel cache and pip's `--no-index --find-links` options. Do not silently fetch dependencies.

## Test sequence

1. Static compilation:
   `python -m compileall -q worldcore staging/sprint31`
2. Existing product regression suite:
   `python -m pytest -q`
3. Sprint 31 staging tests:
   `python -m pytest -q staging/sprint31/tests`
4. Lint when Ruff is installed:
   `ruff check worldcore tests staging/sprint31`
5. Dependency consistency:
   `python -m pip check`
6. Manual Free Core offline verification in a network-disabled environment, using a disposable data directory:
   - start the supported local application;
   - verify health and local authentication;
   - create and retrieve local records;
   - verify SQLite persistence;
   - export and restore a backup;
   - verify no paid provider, billing or remote licence service is required.
7. Security and tenant-isolation regression:
   - verify cross-tenant reads and writes are denied;
   - verify unauthenticated and insufficiently authorized calls fail closed;
   - verify secrets do not appear in logs;
   - verify backup and restore do not expose another tenant's data.

## Acceptance criteria

Ubuntu verification is accepted only when all required commands finish with exit code 0, no critical/high security findings remain, the offline Free Core checks pass, and evidence is attached to the exact candidate commit. A skipped test is not a pass. A staging-only pass does not prove that the production application is integrated or release-ready.

## Evidence record

Fill this in after the real run:

- Ubuntu release:
- Architecture:
- Python version:
- Candidate commit:
- Dependency lock / package inventory:
- Full repository pytest result:
- Staging pytest result:
- Ruff result:
- pip check result:
- Offline Free Core result:
- Backup/restore result:
- Tenant-isolation result:
- Open findings:
- Operator and date:
