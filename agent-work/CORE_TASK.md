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

**This file is an assignment, not evidence that an agent process has started.**
