# Agent 05 — AI Personal X

**Canonical GitHub Issue:** #17
**Scope:** Osobní asistent – integrace s jádrem.

## Working branch
`agents/agent-05-ai-personal-20261222`

## Integration base
`integration/worldcore-unification-20261222` (see `worldcore/ai/agent_fleet.py`). Do not target `worldcore-development` unless coordinator changes the official runner contract.

## Assignment
Zajisti bezpečné napojení Personal X na account/session, consent, orchestrator a audit. Consent není aktivní OAuth spojení. Nedokončené OAuth/token storage/provider adaptéry jasně označ jako nepodporované. Přidej integrační testy a zachovej opt-in.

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
1. Inspect existing frontend/backend and implement a real Personal X workflow, not a static catalogue mockup.
2. Connect authenticated account/session → workspace → assistant request → authorized task → result → document/calendar action through APIs from agents 02–04.
3. Implement concise response settings and multilingual UI foundations; preserve user language and explicit response/voice activation preferences.
4. Voice capture/listening must be opt-in, visibly controllable and stoppable; no hidden always-on recording. Store consent state separately from OAuth connection state.
5. Separate personal and organization data, permissions, history and service tiers. Never expose another tenant's files or calendar.
6. Integrations such as mail, calendar, messaging and external providers must show connected/not connected/unsupported accurately; do not fake a successful connection.
7. Add API/UI tests for sign-in/session, workspace, task, document, calendar, consent denied/granted and tenant isolation.
Acceptance: one demonstrable vertical user journey backed by working APIs; list all unfinished integrations and security assumptions.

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