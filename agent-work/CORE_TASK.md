# Agent 07 — PICO

**Canonical GitHub Issue:** #19
**Scope:** PICO jako bezpečná core služba.

## Working branch
`agents/agent-07-pico-analytics-20261222`

## Integration base
`integration/worldcore-unification-20261222` (see `worldcore/ai/agent_fleet.py`). Do not target `worldcore-development` unless coordinator changes the official runner contract.

## Assignment
Prověř tenant isolation pro všechny PICO routy, historii, mazání a export. Zachovej deterministickou deskriptivní analytiku. Oprav chyby API/auth a přidej cross-tenant negativní testy a regresní testy.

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
1. Inventory PICO routes, data models, stores, calculations, dashboards and exports.
2. Require authenticated actor and server-derived tenant scope on every endpoint; client-supplied tenant identifiers cannot grant access.
3. Complete validated observation ingestion, deterministic descriptive analytics, time-series summaries and authorized dashboard/export.
4. Normalize API behavior for authentication, authorization, missing resources and invalid input (401/403/404/422 as appropriate).
5. Enforce input size, numeric/date bounds, safe aggregation and resource limits; handle empty and malformed datasets.
6. Coordinate storage/migrations with Agent 03 and authorization with Agent 02; document all schema/API changes.
7. Add cross-tenant negative tests, empty data, invalid values, boundary limits, concurrent writes and deterministic analytical fixtures.
Acceptance: tested write → analyze → retrieve dashboard/export flow with reproducible results.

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