# Agent 01 — Chief Coordinator

**Canonical GitHub Issue:** #13
**Scope:** Řízení integrace a architektury.

## Working branch
`agents/agent-01-coordination-20261222`

## Integration base
`integration/worldcore-unification-20261222` (see `worldcore/ai/agent_fleet.py`). Do not target `worldcore-development` unless coordinator changes the official runner contract.

## Assignment
Proveď audit všech otevřených PR a deseti agentních větví. Urči jedinou integrační posloupnost pro integration/worldcore-unification-20261222. Zkontroluj duplicity, konflikty, závislosti a rozpory dokumentace. Nepřepisuj zdrojové moduly ostatních agentů. Vytvoř integrační matici: modul, vlastník, větev, závislosti, testy, stav, blokery. Navrhni pořadí slučování a seznam release blockerů.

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
1. Inspect all open PRs, all ten agent branches, repository tree, root AGENTS.md and coordination STATUS/MESSAGES/DECISIONS.
2. Build an evidence-based inventory of implemented, partial, missing and conflicting modules; cite exact paths and commit SHAs.
3. Produce a dependency graph and a sequenced integration plan. Required dependency order: Agent 02 + 03 foundations; Agent 04 orchestration; Agent 05 Personal X and Agent 06 Plugin Hub; Agent 07 PICO, Agent 08 jurisdiction registry and Agent 09 Business OS; Agent 10 release readiness.
4. Define shared contracts with agents 02/03: actor identity, tenant context, authorization decision, task envelope, persistence/migration conventions, audit event.
5. Review every handoff for tests, security, migration compatibility and branch ancestry. Reject unsupported claims and request fixes.
6. Maintain STATUS.md, MESSAGES.md, DECISIONS.md. Never claim a module is complete without code and test evidence.
Acceptance: dependency matrix, conflict report, API/schema decision records, reviewed handoffs and release-blocker list. Do not implement other agents' modules.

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