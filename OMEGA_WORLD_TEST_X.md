# OMEGA WORLD TEST X

OMEGA WORLD TEST X is a local-first acceptance-testing application for the
OMEGA control plane in GLOBALBROKERAI – WORLD CORE X.

It is a separate operator-facing test runner, not part of OMEGA's production
decision or execution authority. It does not enable external dispatch, cloud
operations, policy changes, or provider connections.

## Current implementation

- Dedicated acceptance-suite runner and structured JSON evidence report.
- Test outcome, duration, failure details, timestamps and explicit limitations.
- FastAPI endpoints for runner status, latest in-process report and explicit run.
- React dashboard panel with clickable run, refresh, result counts and failure details.
- The API invokes only the fixed repository-owned acceptance suite. No shell
  command, arbitrary test path or user-supplied process argument is accepted.
- Concurrent runs are rejected; execution has a 15-minute timeout.
- No GitHub Actions requirement and no external network calls by the runner.

## Start the application

Install the project and development dependencies:

```bash
python -m pip install -e ".[dev]"
```

Start the local API:

```bash
worldcore-serve
```

In a second terminal:

```bash
cd frontend
npm install
npm run dev
```

Open the Vite development address shown by the terminal. The OMEGA WORLD TEST X
panel is embedded in the existing WORLDCORE IDE dashboard.

## API

- `GET /omega-world-test-x/status` — suite and pytest availability.
- `GET /omega-world-test-x/latest` — latest report held by the current API process.
- `POST /omega-world-test-x/run` — execute the fixed acceptance suite and return its report.

The endpoints follow the same WORLDCORE API bearer-token middleware as the rest
of the application. Keep the API bound to loopback unless a properly protected
deployment is deliberately configured.

## CLI

Run directly from the repository root:

```bash
omega-world-test-x run --repo-root . --report reports/omega-acceptance.json
```

Or:

```bash
python -m omega_world_test_x.cli run --repo-root . --report reports/omega-acceptance.json
```

Exit codes: 0 = suite passed, 1 = one or more tests failed, 2 = runner/setup
error. A passing result means only that the currently included acceptance
suite passed. It is not a penetration-test result, independent audit, or
formal certification.

## Current test scope

The acceptance suite checks the declared ten-function / one-thousand-entry
topology, registry-to-runtime mapping, capability declarations, evidence
lifecycle and audit activity, governance restrictions, execution records,
security boundaries, unknown identifiers and disabled production mutation
controls.

## Explicit limitations

A passing acceptance suite does not prove all 1,000 subfunctions are fully
implemented. Live provider integration, penetration testing, performance and
stress campaigns, destructive recovery tests, historical trend analysis,
signed evidence bundles and independent certification are not claimed as
implemented by this increment.
