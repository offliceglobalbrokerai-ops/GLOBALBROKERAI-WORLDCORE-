# Agent 02 — Kernel & Security

**Canonical GitHub Issue:** #14
**Scope:** Kernel, autorizace a bezpečnostní hranice.

## Working branch
`agents/agent-02-kernel-security-20261222`

## Integration base
`integration/worldcore-unification-20261222` (see `worldcore/ai/agent_fleet.py`). Do not target `worldcore-development` unless coordinator changes the official runner contract.

## Assignment
Dokonči kernel pro první stabilní WORLD CORE X: lifecycle, capability checks, authz na všech relevantních operacích, bezpečné chyby, audit, konfigurace a recovery. Prověř tenant context a legacy neomezené routy. Plugin/agent kód nikdy nespouštěj uvnitř API procesu; bez OS sandboxu fail closed. Přidej regresní a negativní testy. Zachovej Free Core.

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
