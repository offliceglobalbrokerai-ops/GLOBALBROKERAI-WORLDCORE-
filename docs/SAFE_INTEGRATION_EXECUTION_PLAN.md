# Safe Integration Execution Plan — WORLD CORE X

Date: 2026-12-25
Status: execution plan prepared; source integration not yet validated.

## Non-negotiable safeguards
- Preserve every existing branch, pull request, commit and submodule.
- Do not merge unverified source changes into `main`.
- Do not add, enable, or run GitHub Actions.
- Do not retarget stacked pull requests until their commit ancestry has been reconstructed.
- Treat GitHub's `mergeable` value as a merge-conflict signal only, not as evidence that code builds or tests pass.
- Keep OMEGA and AI Orchestrator as separate architectural domains with explicit versioned interfaces.

## Verified current PR ancestry
| PR | Domain | Head | Current base | Required action |
|---:|---|---|---|---|
| 59 | OMEGA + WORLDCORE foundation | `feature/omega-central-control-plane` | `main` | Review as a high-risk foundation; do not merge wholesale |
| 67 | AI Orchestrator 001 | `feature/ai-orchestrator-500-integration` | PR #59 head | Extract/replay only its own commits onto a clean integration base |
| 68 | OMEGA Decision Center | `feature/omega-decision-center-500-integration` | PR #67 head | Rebuild on OMEGA foundation, excluding AI Orchestrator ancestry |
| 69 | OMEGA Governance & Security | `feature/omega-governance-security-500-pretest` | PR #68 head | Keep in OMEGA sequence after #68 is rebuilt |
| 70 | OMEGA Execution & Automation | `feature/omega-execution-automation-500-pretest` | PR #69 head | Keep in OMEGA sequence after #69 |
| 71 | AI Orchestrator 005–008 | `feature/ai-orchestrator-005-008-2000-integration` | PR #70 head | Rebuild on AI Orchestrator base, excluding OMEGA ancestry |
| 66 | OMEGA six-function expansion | `feature/omega-six-function-integration` | PR #59 head | Review as a parallel OMEGA batch; reconcile overlaps before sequencing |
| 72 | Clickable tree and inventory | `integration/worldcore-unified-tree-20261225` | `integration/globalbrokerai-unified-20261223` | Keep Draft until frontend integration/build validation |

## Confirmed collision groups
- OMEGA: `worldcore/omega.py`, `worldcore/omega_coordination.py`, `worldcore/omega_governance_function.py`, `worldcore/omega_execution_function.py`, associated registries and tests.
- AI Orchestrator: `worldcore/ai/central_coordination.py`, `worldcore/ai/capability_runtime.py`, `worldcore/agent_store.py`, `worldcore/agents.py`, `worldcore/app.py`, `worldcore/database.py`, `worldcore/ai/worker.py`, `pyproject.toml`.
- Kernel/security: `worldcore/kernel/runtime.py`, `worldcore/kernel/store.py`, `worldcore/kernel/atomic.py`, `worldcore/plugins/sandbox.py`, `worldcore/app.py`, database and security tests.
- Frontend: PR #59 and PR #72 both modify `frontend/src/App.tsx`; #59 also changes `frontend/src/api.ts`.

## Safe execution sequence
1. Obtain a full local clone and preserve remote refs for all source branches.
2. Record a clean baseline commit and create separate integration branches for OMEGA, AI Orchestrator, Kernel/Security, Plugin Hub and UI.
3. Reconstruct PR-owned commits using their GitHub commit lists. Replay only commits unique to each PR; do not copy a stacked branch wholesale.
4. Rebuild OMEGA #68 → #69 → #70 on the OMEGA foundation, after excluding #67 ancestry. Review #66 independently for overlapping OMEGA functionality.
5. Rebuild AI Orchestrator #67 and #71 on its own clean base, importing only the agreed OMEGA API contracts rather than OMEGA implementation commits.
6. Review kernel/security PRs #61, #62, #64 and #65 separately. Resolve shared-file conflicts manually and preserve fail-closed behavior, tenant boundaries, atomicity and recovery guarantees.
7. Integrate Plugin Hub #7 before dependent earning-engine PR #8.
8. Reconcile frontend PR #57/#72 with #59 by merging the tree component once into the final app shell.
9. Keep legal datasets, PICO, research labs, device bridges and repair tooling as separately versioned components connected through documented APIs.
10. Run local Python tests, Ruff, frontend build and security/recovery suites; save exact commands, environment, commit SHA and outputs.
11. Only after independent review and passing validation should a non-Draft merge proposal be made.

## Explicit exclusion
PR #1 changes `.github/workflows/ci.yml` and adds `.github/workflows/enterprise-kernel.yml`. It is excluded from integration in its current form because the project owner has prohibited GitHub Actions.

## Validation truth
The GitHub metadata and changed-file lists were inspected. No pytest, Ruff, frontend build, runtime, security or recovery test has been executed in this integration session. No source PR has been merged and `main` has not been changed. A clean local clone is required to safely replay commits and run the project's own test commands.
