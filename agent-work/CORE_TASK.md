# Agent 03 — Free Core & Database

**Canonical GitHub Issue:** #15
**Scope:** Databáze, migrace a trvalé Free Core.

## Working branch
`agents/agent-03-free-core-database-20261222`

## Integration base
`integration/worldcore-unification-20261222` (see `worldcore/ai/agent_fleet.py`). Do not target `worldcore-development` unless coordinator changes the official runner contract.

## Assignment
Prověř SQLite store, schéma a migrace, transakce, obnovu po přerušení, integritu a tenant scoping. Oprav známé chyby persistence a migrations. Zajisti permanentní local-first Free Core bez billing, cloudu, remote license validation nebo povinných placených API. Přidej testy migrací, obnovy, izolace a exportu. Žádné destruktivní migrace.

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
