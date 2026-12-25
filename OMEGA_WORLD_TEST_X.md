# OMEGA WORLD TEST X

OMEGA WORLD TEST X is a local-first acceptance-testing application for the
OMEGA control plane in GLOBALBROKERAI – WORLD CORE X.

It is a separate operator-facing test runner, not part of OMEGA's production
decision or execution authority. It does not enable external dispatch, cloud
operations, policy changes, or provider connections.

## Current MVP

- Dedicated acceptance-suite runner.
- Structured JSON evidence report.
- Test outcome, duration, failure details, timestamps and explicit limitations.
- No GitHub Actions requirement and no external network calls by the runner.

## Install

From the repository root:

```bash
python -m pip install -e ".[dev]"
```

## Run

```bash
omega-world-test-x run --repo-root . --report reports/omega-acceptance.json
```

Or without installing the console entry point:

```bash
python -m omega_world_test_x.cli run --repo-root . --report reports/omega-acceptance.json
```

Exit codes: 0 = suite passed, 1 = one or more tests failed, 2 = runner/setup
error. A passing result means only that the currently included acceptance
suite passed. It is not a penetration-test result, independent audit, or
formal certification.

## Planned product layers

The application is designed to grow into a dashboard with module-level
coverage, functional/integration/security/performance/recovery campaigns,
historical comparisons, signed evidence bundles and release gates. Those
capabilities must not be presented as implemented until their test engines
and evidence handling are delivered and verified.
