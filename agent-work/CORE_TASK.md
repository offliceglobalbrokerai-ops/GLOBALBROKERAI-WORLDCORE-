# Agent 08 — Jurisdiction Registry

**Canonical GitHub Issue:** #20
**Scope:** Verzionovaný registr jurisdikcí.

## Working branch
`agents/agent-08-jurisdictions-20261222`

## Integration base
`integration/worldcore-unification-20261222` (see `worldcore/ai/agent_fleet.py`). Do not target `worldcore-development` unless coordinator changes the official runner contract.

## Assignment
Zajisti verzovaná právní metadata se zdroji, platností, stavem ověření a testy. Neoznačuj neověřené profily jako právně potvrzené. Jádro nesmí dělat právní rozhodnutí.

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
1. Inventory existing jurisdiction and legal-source data files, schemas, loaders and validators.
2. Define stable structured records: record ID, jurisdiction, authority/court, source URI/citation, source hash, version, publication date, effective-from/to, verification state, relations and test evidence.
3. Separate verified primary-source facts, unverified imported data, derived analysis and missing information; never promote an unverified record to verified.
4. Validate hashes, dates, jurisdiction identifiers, references, duplicate/conflicting records, broken relations and source availability.
5. Preserve source provenance and historical versions; changes must be traceable and non-destructive.
6. Do not encode legal decisions in the kernel or present generated summaries as legal advice. Use explicit jurisdiction scope.
7. Coordinate storage and migrations with Agent 03 and integration with Agent 01; add schema, import and completeness tests.
Acceptance: machine-validatable jurisdiction registry, provenance report, validator tests and transparent data-gap list. Never invent statutes, courts or source URLs.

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