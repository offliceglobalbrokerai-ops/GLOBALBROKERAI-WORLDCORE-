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

## Complete work package
1. Inventory all SQLite stores, schemas, migrations and data access paths; document ownership and tenant scoping.
2. Define shared persistence conventions with Agent 02: transactions, foreign keys, schema versioning, UTC timestamps, error handling and migration rollback/safety.
3. Fix migration ordering, concurrent startup, legacy data preservation, interrupted writes, recovery, integrity checks and backup/restore.
4. Ensure local Free Core data remains usable offline, indefinitely, without billing, cloud, remote licence checks or paid AI.
5. Enforce explicit local scope (tenant_id IS NULL) and organization scope on every query; prevent cross-tenant read/write/claim/export.
6. Add migration tests from representative legacy schemas, data-preservation tests, concurrency tests, foreign-key checks, backup/restore and tenant-isolation tests.
7. Document schema changes and compatibility with existing databases; never silently drop user data.
Acceptance: deterministic migration suite, data integrity proof and API/storage contract for agents 04, 05, 07, 08 and 09.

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