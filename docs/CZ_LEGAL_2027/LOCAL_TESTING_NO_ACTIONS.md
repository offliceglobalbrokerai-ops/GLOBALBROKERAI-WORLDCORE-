# Local-only testing (GitHub Actions disabled)

## Safety policy
- The repository does not use GitHub Actions for tests or builds.
- The previous manual-only workflow file was removed from this branch.
- Test execution is started only by the developer on their own Termux/Ubuntu machine.
- The runner does not install packages, download data, contact e-Sbírka, call APIs,
  upload artifacts, or create cloud jobs.
- Test fixtures use temporary/local SQLite databases and synthetic records.

## Run
From the repository root:

```bash
bash scripts/run_legal_tests_local.sh
```

If pytest is already installed in the active environment, the command runs the legal
unit-test group. If pytest is absent, the script stops and prints an optional manual
installation command. It does not install anything automatically.

To select a particular Python interpreter:

```bash
PYTHON_BIN=python3.11 bash scripts/run_legal_tests_local.sh
```

## What is covered
- JSON-LD extraction and local SQLite import.
- Streaming import and bounded batch handling.
- Provision version date intervals.
- Source identifier reconciliation.
- e-Sbírka record mapping.
- Legal graph staging and idempotency.
- Presence of the 43-entry dataset inventory and honest import-status flags.

## Limits
A passing synthetic unit test does not prove that the real e-Sbírka distributions were
downloaded, that the field mapping covers every live record, or that all Czech legal
provisions are present. Those checks require real official snapshots and independent
identifier inventories. Do not mark coverage complete until those audits pass.
