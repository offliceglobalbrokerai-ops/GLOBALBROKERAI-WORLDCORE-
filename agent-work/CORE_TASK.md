# Agent 04 — AI Orchestrator

**Canonical GitHub Issue:** #16
**Scope:** Řízení AI úloh a providerů.

## Working branch
`agents/agent-04-ai-orchestrator-20261222`

## Integration base
`integration/worldcore-unification-20261222` (see `worldcore/ai/agent_fleet.py`). Do not target `worldcore-development` unless coordinator changes the official runner contract.

## Assignment
Dokonči bezpečný orchestrator: explicitní provider routing, task lifecycle, atomic claims, crash recovery/leases, cancellation, bounded retries, timeouts a audit. Bez silent paid-provider fallback. Přidej lokální testy s fake providerem; live Ollama testy označ odděleně. Zajisti, že úlohy respektují tenant, capability a consent.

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
1. Define a provider-neutral task envelope with request ID, actor, tenant, capability, consent, input schema, deadline and audit correlation.
2. Implement bounded scheduling/concurrency, atomic worker claims, heartbeat/lease renewal, timeout, cancellation, retry policy and crash recovery.
3. Integrate only with the trusted identity/authorization contract from Agent 02 and persistence contract from Agent 03.
4. Provider routing must be explicit and user/config controlled. Never silently send data to a paid or remote provider; local provider remains supported.
5. Prevent duplicate execution with idempotency keys and durable state transitions. Validate provider outputs and classify safe errors.
6. Add deterministic fake-provider tests for success, failure, timeout, cancellation, retry cap, restart recovery, concurrency, tenant boundary and consent denial.
7. Document extension interface for future agents and AI Personal X; do not build UI or bypass kernel controls.
Acceptance: end-to-end local task execution with deterministic tests and measured resource bounds.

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