# Agent 09 — Business OS

**Canonical GitHub Issue:** #21
**Scope:** Kompatibilita Business OS s jádrem.

## Working branch
`agents/agent-09-business-os-20261222`

## Integration base
`integration/worldcore-unification-20261222` (see `worldcore/ai/agent_fleet.py`). Do not target `worldcore-development` unless coordinator changes the official runner contract.

## Assignment
Zmapuj existující služby a jejich závislosti na účtech, organizacích, rolích, tenant scope, auditu a API. Nezapínej skutečné platby. Přidej minimální integrační testy.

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
1. Inventory Business OS domains: organizations, memberships, roles, CRM, customers, sales, projects, finance, offers, orders and commerce.
2. Map each service to authenticated actor, organization/tenant, permissions, audit and persistence contracts from agents 02/03.
3. Implement a coherent tenant-safe workflow: create organization → add customer → create project → prepare offer → record enquiry/order state.
4. Enforce role checks, ownership, validation, transactional consistency, idempotency and audit history.
5. Keep money movement and payment-provider calls disabled. Finance examples and payment states must be explicitly sandbox/test data, not real balances or completed payments.
6. Add API integration tests for happy path, unauthorized role, cross-tenant access, duplicate requests, transaction rollback and audit events.
7. Document API contracts and UI integration needs; do not create disconnected mock screens.
Acceptance: working Business OS vertical API flow with tenant-isolation and transaction tests.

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