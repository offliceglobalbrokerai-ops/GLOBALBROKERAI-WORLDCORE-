# Project-wide integration plan — WORLD CORE X

**Snapshot date:** 2026-12-26  
**Purpose:** coordinate the active integration stack across the platform without treating an open pull request, a registered API route, or a passing unit test as proof of production readiness.

## Non-negotiable development constraints

- Do not add, enable, or depend on GitHub Actions.
- Do not merge to `main` without explicit approval and completed review.
- Preserve existing work; inspect a target file and its current branch before editing it.
- Keep the core local-first. Hosted services, paid model providers, remote storage, and network integrations must be opt-in.
- No silent paid-provider fallback.
- The Kernel is an enforcement boundary for declared capabilities; OMEGA is the supervisory control plane; the AI Orchestrator routes explicit work; domain services own their data and business rules.
- Plugin manifests and packages are data until a separately reviewed runtime and OS sandbox are configured. Application-level permission checks are not an OS sandbox.
- Never describe a component as connected, tested, secure, or production-ready without evidence from the relevant end-to-end checks.

## Active integration stack

The following pull requests were fetched from GitHub on 2026-12-26. All five were **open, Draft, unmerged**, and GitHub reported them as mergeable at the time of inspection.

| PR | Scope | Head branch | Base branch | Compare result |
|---|---|---|---|---|
| #81 | OMEGA 001–004 and AI Orchestrator 001 | `integration/worldcore-001-004-connected-20261226` | `integration/omega-foundation-20261226` | 58 ahead, 0 behind; 35 changed files |
| #82 | Programming language ecosystem and Termux checkout | `feature/programming-language-ecosystem-20261226` | PR #81 head | 5 ahead, 0 behind; 5 changed files |
| #83 | Language ecosystem connection to Orchestrator, OMEGA and IDE | `feature/language-ecosystem-omega-ide-20261226` | PR #82 head | 18 ahead, 0 behind; 11 changed files |
| #84 | Web Development & Engineering Engine | `feature/web-development-engine-20261226` | PR #83 head | 5 ahead, 0 behind; 4 changed files |
| #85 | Web Development Engine + IDE Project Builder integration | `feature/web-development-omega-ide-integration-20261226` | PR #84 head | 109 ahead, 0 behind; 19 changed files |

These are stacked dependencies, not five independent merge candidates. Review and validate the dependency chain in order. A mergeable flag only describes GitHub's merge-conflict assessment; it does not mean tests passed or that the feature is production-ready.

## Platform integration map

| Layer | Responsibility | Required integration contract |
|---|---|---|
| WORLDCORE Kernel | Module lifecycle, capability grants, audit and operational boundary | Deny by default; validate module state and exact capability before protected operations; persist auditable decisions |
| OMEGA Central Brain | Supervisory control, governance, decision and execution coordination | Read truthful health/evidence from services; do not bypass Kernel enforcement or claim success without execution evidence |
| AI Orchestrator | Provider-neutral task coordination and routing | Explicit provider selection; no silent paid fallback; bounded task lifecycle, cancellation and failure reporting |
| Plugin Engine / Plugin Hub | Plugin catalogue, package metadata, dependency and permission handling | Treat packages as inert data until a reviewed OS sandbox is available; tenant and version checks must fail closed |
| API and persistence | Authenticated service boundary and durable domain data | Derive tenant/workspace identity from authenticated context; validate inputs; use additive schema changes and isolation tests |
| Language ecosystem | Language/toolchain capability catalogue and local Termux support | Report tool presence as discovery only; do not install or execute tools as a side effect of catalogue access |
| Web Development Engine | Web project capability and engineering service catalogue | Expose truthful capability state and explicit safety boundaries |
| WORLDCORE IDE / Project Builder | User-facing control surface, project metadata and text workspace | Workspace ownership from authenticated account; path/symlink/size checks; text-only editing unless a separate execution sandbox is approved |
| PICO and intelligence domains | Descriptive analytics and domain-owned records | Preserve provenance, tenant isolation and deterministic behavior where specified |
| Termux and desktop runtime | Local installation and supported launch lifecycle | Loopback by default; guarded remote binding; device-specific validation before support claims |

## Added cross-layer runtime regression contracts (not yet executed)

- `tests/test_platform_integration_contracts.py` verifies API-to-OMEGA service identity, truthful IDE connection reporting, read-only catalogue routes, and no-install/no-user-code-execution declarations.
- `tests/test_megameta_runtime_contracts.py` verifies explicit AI provider selection/no fallback, Kernel deny-by-default capability grants and revocation, and Plugin Engine enablement + declared-permission + explicit-grant enforcement.
- `tests/test_ide_project_history_security.py` adds coverage for account/path isolation of file history, the 50-version retention bound, preserving the edited content as a snapshot during restore, and rejecting symlinked account/project workspace roots.
- These tests are authored regression checks only. Their presence does not establish that they pass; run them in the target Python environment.

## Required project-wide verification gates

Run the repository's local verifier from the project root when the environment has the required dependencies:

```bash
bash scripts/verify_local.sh
```

The script runs Ruff, the Python test suite, and the frontend production build. It does not install dependencies and does not invoke GitHub Actions. Record the exact environment and complete output for each run.

In addition to the repository-wide command, complete these targeted checks:

1. **Kernel and OMEGA:** module lifecycle, dependency ordering, capability denial, audit integrity, health reporting, governance and decision evidence.
2. **Orchestrator:** explicit provider routing, worker/task lifecycle, authorization, error isolation, cancellation/recovery behavior and no paid-provider fallback.
3. **Plugin Engine:** manifest validation, package integrity, dependency resolution, tenant/version grants, disabled-by-default execution and supervisor/sandbox boundary.
4. **API and persistence:** authentication, authorization, tenant/workspace isolation, schema initialization/upgrades, malformed IDs, path traversal and symlink rejection.
5. **Language ecosystem:** catalogue contract, unavailable toolchains, Termux script safety and integration with OMEGA/IDE.
6. **Web Development Engine:** service binding, catalogue API, read-only discovery and truthful availability states.
7. **IDE Project Builder:** account/workspace ownership, create/list/read/write/rename/delete, revision history/restore, editor interactions and frontend build.
8. **PICO and domain services:** deterministic outputs, source provenance, tenant boundaries and invalid-input handling.
9. **Termux:** installation, restart, loopback-only binding, storage constraints and actual Android device smoke test.
10. **Cross-layer end-to-end:** authenticate -> open workspace -> create project -> inspect capabilities -> request an explicitly permitted operation -> record OMEGA/Kernel evidence -> verify audit trail.

## Completion and release policy

A pull request may move from Draft only after:
- its direct dependencies have been reviewed;
- targeted tests and the local full verification command pass in a recorded environment;
- frontend typecheck/build passes where frontend files changed;
- API and UI behavior are checked together for the affected user journey;
- security boundaries and failure paths are tested;
- documentation matches the implemented behavior.

A release candidate additionally requires a clean integration branch, reproducible local installation, backup/recovery procedure, supported-device smoke tests, dependency/security review, and a documented rollback path.

## Current evidence gaps

- The PR metadata inspection above did not execute tests, Ruff, frontend build, browser tests, or Android/Termux smoke tests.
- The open PRs remain Draft and unmerged.
- No production deployment or global-market readiness is implied by this integration plan.
- Existing roadmap percentages are estimates, not test-pass rates or release certification. Recalculate them only from a defined evidence checklist.
