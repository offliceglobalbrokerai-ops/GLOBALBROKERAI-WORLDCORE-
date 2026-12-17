# Whole-repository audit and repair plan

## Purpose
Audit the repository component by component and repair confirmed defects on this isolated branch while preserving the existing Free Core behavior and interfaces.

## Safety constraints
- Base branch: `main`; this branch is isolated and must not be merged automatically.
- Do not add, enable, invoke, or depend on GitHub Actions for this audit.
- Do not deploy, publish, run migrations, or modify production systems.
- Do not add paid-only requirements to Free Core or remove existing free capabilities.
- Preserve existing public APIs and configuration defaults unless a verified defect requires a backward-compatible correction.
- Never weaken authentication, authorization, tenant isolation, validation, or error handling to make tests pass.
- Do not claim a test passed unless it was actually executed and its result recorded.

## Audit coverage
Review every tracked source/configuration/documentation area, including:
1. Python package and application entry points.
2. Kernel: capabilities, config, events, health, registry, runtime, and store.
3. API routes, middleware, authentication, authorization, and organization boundaries.
4. Task queue/store and tenant scoping.
5. PICO and all persistence/data-access methods.
6. Intelligence and other domain stores.
7. Plugin runtime, plugin interfaces, SDK, and capability enforcement.
8. Frontend TypeScript/TSX, routing, API client, and build configuration.
9. Scripts, especially Termux install/start scripts.
10. Tests, fixtures, dependency/configuration files, and documentation.

## Method (no Actions)
- Read the complete tracked file inventory and inspect source files directly.
- Run static/manual checks only where an execution environment is available; no GitHub Actions are used.
- For each finding, record file and line, severity, impact, reproduction/evidence, and proposed repair.
- Fix only confirmed defects; add focused regression tests for each repair.
- Review the diff for Free Core compatibility and security regressions.
- If a check cannot be executed locally, mark it NOT RUN rather than PASS.

## Free Core invariants
- Existing free/local single-user operation remains available without a paid account, license, subscription, or external service.
- Tenant isolation must not break legacy local records (including the intended `tenant_id IS NULL` scope).
- Paid/enterprise features remain optional and cannot become mandatory dependencies for Free Core.
- Existing documented free commands, defaults, and API behavior remain compatible.

## Completion criteria
- Every tracked area is marked reviewed, with findings or an explicit no-finding note.
- Confirmed critical/high findings are repaired or explicitly blocked with rationale.
- Regression tests cover each security/data-isolation repair.
- Python lint/tests, shell syntax checks, and frontend build are reported separately as PASS, FAIL, or NOT RUN.
- A final report lists changed files, unresolved risks, exact commands/results, and confirms that no Actions, merge, or deployment were performed.
