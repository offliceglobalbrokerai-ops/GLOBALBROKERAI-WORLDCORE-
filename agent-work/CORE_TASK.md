# Agent 06 — Plugin Hub

**Canonical GitHub Issue:** #18
**Scope:** Manifesty, oprávnění a bezpečná správa pluginů.

## Working branch
`agents/agent-06-plugin-hub-20261222`

## Integration base
`integration/worldcore-unification-20261222` (see `worldcore/ai/agent_fleet.py`). Do not target `worldcore-development` unless coordinator changes the official runner contract.

## Assignment
Dokonči plugin lifecycle, manifest/schema validation, integrity, dependency checks, grants a audit. Instalace balíčku nesmí spouštět jeho kód. Runtime execution musí být vypnutý/fail-closed, dokud není nezávisle ověřen OS sandbox s limity a izolací. Přidej adversarial archive/manifest testy.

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
1. Inventory current plugin catalogue, package store, manifests, install/update/remove code and permissions.
2. Define and validate a versioned manifest: stable plugin ID, publisher, version, compatibility, description, requested capabilities, integrity hash and lifecycle metadata.
3. Validate archive paths, file types, size limits, symlinks, traversal, duplicate files, manifest schema and dependency constraints before installation.
4. Installation must never execute plugin code. Verify publisher/integrity separately from runtime permission.
5. Bind grants to trusted actor and tenant; audit install/update/disable/remove and permission changes.
6. Runtime execution stays disabled/fail-closed unless Agent 02 supplies a verified OS sandbox interface. No import-and-execute inside API.
7. Catalogue may display plans/prices but must not claim payment or activate billing; actual payment remains disabled.
8. Add adversarial tests for malicious ZIPs, forged publisher, tampered package, invalid manifest, incompatible version, cross-tenant access and sandbox unavailable.
Acceptance: secure catalogue/install lifecycle, API tests and explicit runtime limitations.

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