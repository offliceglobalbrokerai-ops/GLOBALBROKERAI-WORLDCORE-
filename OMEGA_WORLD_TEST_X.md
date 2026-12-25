# OMEGA WORLD TEST X

OMEGA WORLD TEST X is a local-first operator application for testing the OMEGA
control plane in GLOBALBROKERAI – WORLD CORE X.

It is a separate testing tool, not part of OMEGA's production decision or
execution authority. It does not enable external dispatch, cloud operations,
policy changes, or provider connections.

## Implemented control-center sections

The dashboard exposes allowlisted test profiles:

- **Central Brain:** focused registry, 100-subfunction runtime dispatch, and ordered chain tests.
- **Functional:** OMEGA acceptance, registry/runtime mapping, and individual function suites.
- **Integration:** central-brain chain, evidence runtime, coordination, context, and connector tests.
- **Security:** API authorization, kernel hardening, plugin archive/sandbox, and tenant-isolation tests.
- **Recovery:** database, kernel atomicity, and self-repair tests.
- **Regression:** the selected OMEGA test suites are rerun together.
- **Stress:** bounded, local-only concurrent read access to the OMEGA function registry.

A profile is enabled only when every suite declared for it exists in the repository.
The backend accepts profile identifiers only from the fixed allowlist in
`omega_world_test_x/profiles.py`; it never accepts arbitrary paths or shell
commands from the browser.

## Stress profile scope and limits

The stress profile currently measures only the read-only OMEGA function registry:
bounded concurrent lookups, observed worker concurrency, p50/p95/maximum lookup
latency, throughput, and peak traced Python memory. The report also states
whether memory tracing was already active before the run; in that case the
memory value is the process-wide traced peak. Defaults are 8 workers and
512 lookups. Hard limits are 16 workers and 2,000 lookups.

It does not load the HTTP API, database writes, AI providers, external connectors,
or production services. It is a safe baseline harness, not a full-system load,
endurance, capacity, or resource-saturation certification. The profile must not
be represented as evidence of production capacity.

## Implemented application features

- React dashboard panel embedded in the existing WORLDCORE IDE.
- Profile selection, run action, refresh, result counts and per-test failure details.
- FastAPI endpoints for status, latest in-process report and profile execution.
- Structured JSON evidence with timestamps, profile, suite list, test outcomes,
  durations, failures and explicit limitations.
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

- `GET /omega-world-test-x/status` — runner availability and profile readiness.
- `GET /omega-world-test-x/latest` — latest report held by the current API process.
- `POST /omega-world-test-x/run` — run the functional profile.
- `POST /omega-world-test-x/run/{profile_id}` — run one allowlisted profile.

The endpoints follow the same WORLDCORE API bearer-token middleware as the rest
of the application. Keep the API bound to loopback unless a properly protected
deployment is deliberately configured.

## CLI

Run the functional profile:

```bash
omega-world-test-x run --repo-root . --profile functional --report reports/omega-functional.json
```

Other implemented profiles: `integration`, `security`, `recovery`, `regression`,
and `stress`.

A passing profile means only that the listed tests passed in that run. It is not
a penetration-test result, independent audit, or formal certification.

## Explicit limitations

The stress profile is a bounded registry microbenchmark only. It does not
measure API, database, AI-provider, connector, multi-tenant, or production
throughput. Recovery profile runs existing non-destructive tests; it is not a
destructive disaster-recovery campaign. External provider integrations are
tested only to the extent covered by the repository's existing tests. The tool
does not prove that all 1,000 OMEGA subfunctions are fully implemented.
