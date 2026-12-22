# Agent 10 — Global Readiness

**Canonical GitHub Issue:** #22
**Scope:** Release readiness, testování a provozní připravenost.

## Working branch
`agents/agent-10-global-readiness-20261222`

## Integration base
`integration/worldcore-unification-20261222` (see `worldcore/ai/agent_fleet.py`). Do not target `worldcore-development` unless coordinator changes the official runner contract.

## Assignment
Vytvoř lokální release test plan bez GitHub Actions. Ověř pytest, Ruff, frontend build, migrations, tenant isolation, secrets/dependencies, backup/restore a Termux smoke test. Testy označ PASS jen po spuštění.

## Mandatory protocol
- Read root `AGENTS.md`, the canonical issue, and `docs/agent-coordination/STATUS.md`, `MESSAGES.md`, `DECISIONS.md` before coding.
- Work only in this branch/worktree. Do not edit another agent's owned files without an acknowledged handoff.
- Never write to `main`, force-push, merge branches, or run GitHub Actions.
- Preserve permanent local-first Free Core.
- Every change needs focused tests. Report exact commands, environment and actual results.
- Before coding, compare branch ancestry with the integration base. Do not independently rebase/merge a stale branch; ask Agent 01 to coordinate.

## Required handoff
Commit SHA, changed files, implementation summary, test output, unrun tests, risks, API/schema/migration changes, and proposed PR into the agreed integration branch.

## Complete work package
1. Inventory packaging, pyproject metadata, entry points, static/data assets, locale profiles, currencies and timezone handling.
2. Create reproducible offline install/build checks for supported Linux and Termux environments; identify unsupported platforms and dependency constraints.
3. Verify wheel/sdist include all required worldcore modules and jurisdiction/data resources; test installed-package imports and CLI entry points.
4. Add locale profile validation for language, country, currency, number/date formats and timezone without assuming one universal default.
5. Document backup, restore, diagnostics, upgrade and rollback procedures; test them against sample local data.
6. Create a manual release checklist for pytest, Ruff, frontend build (if present), migrations, tenant isolation, secrets/dependency audit and Android/Termux smoke test.
7. Do not use GitHub Actions; do not treat a checklist or static inspection as a test run. Record exact commands, environment and outputs.
Acceptance: reproducible package/install evidence, platform support matrix, offline test results and release-blocker report.

## Execution and handoff requirements
- Work only on this agent's branch. First verify the branch contains the agreed integration base; if not, report the exact divergence and wait for coordinator instructions. Do not independently rebase, merge or overwrite another agent's work.
- Read root AGENTS.md and coordination STATUS.md, MESSAGES.md and DECISIONS.md before implementation.
- Coordinate shared contracts with named dependent agents through the coordination message log. Do not duplicate or silently change shared schemas.
- Make small, reviewable commits. Add/update tests with each behavior change. Run the relevant tests locally where execution is available; if not available, say NOT RUN and provide exact commands.
- Never mark work complete without committed code, tests and a handoff. Never claim a test passed without actual output.
- Never write to main, force-push, merge branches, enable GitHub Actions, add paid/cloud dependencies to Free Core, or commit secrets.
- Required final handoff: branch and commit SHA; changed files; implementation summary; exact test commands and results; unrun tests; migration/API changes; known risks; remaining blockers; proposed PR base `integration/worldcore-unification-20261222`.

## Start condition
This assignment is now fully specified in this branch. It does not by itself start an autonomous coding process. Begin implementation only in an execution environment that has repository write access and the required runtime.