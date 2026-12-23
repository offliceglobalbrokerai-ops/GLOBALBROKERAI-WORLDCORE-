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

## Complete work package
1. Map every API route, service and worker entry point; identify unauthenticated, tenant-unscoped and privilege-escalation paths.
2. Define a trusted actor/tenant context from authenticated server-side identity. Never trust tenant_id, role, owner or capability supplied only by the client.
3. Enforce authorization and capability checks on read, write, execute, cancel, export and administrative operations; deny by default.
4. Finish kernel lifecycle, atomic claims, leases/heartbeats, cancellation, bounded retries, crash recovery, idempotency and audit.
5. Review sandbox launcher. Verify actual OS isolation, filesystem boundaries, resource limits, timeout and descendant termination. If required isolation is absent, fail closed; never run untrusted plugin/agent code in the API process.
6. Redact secrets and sensitive payloads from logs; validate config and safe error responses.
7. Add positive and negative tests: unauthenticated, wrong tenant, wrong role, forged tenant, expired lease, duplicate request, cancellation, recovery, sandbox unavailable.
Acceptance: code + focused tests + explicit platform limits; no assertion of sandbox isolation without evidence.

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