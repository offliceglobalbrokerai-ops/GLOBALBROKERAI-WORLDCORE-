# GitHub Integration Dependency & Conflict Audit

**Repository:** `offliceglobalbrokerai-ops/GLOBALBROKERAI-WORLDCORE-`  
**Audit branch:** `integration/worldcore-unified-tree-20261225`  
**Audit date:** 2026-12-25  
**Scope:** all 29 open PRs, branch ancestry, changed-file overlaps, 11 submodule repositories.

## Result
This audit is a dependency and conflict map, not a claim that code is integrated or tested. No source PR was merged and `main` was not changed.

## Blocking architecture findings

1. **OMEGA and AI Orchestrator are mixed in the PR ancestry.** PR #68 (OMEGA Decision Center) targets AI Orchestrator PR #67. PR #71 (AI Orchestrator 005–008) targets OMEGA PR #70. This must be untangled before source merges.
2. **The main shared-file collision zone** includes `worldcore/omega.py`, `worldcore/app.py`, `worldcore/agents.py`, `worldcore/agent_store.py`, `worldcore/database.py`, `worldcore/kernel/runtime.py`, `worldcore/kernel/store.py`, `worldcore/plugins/sandbox.py`, `worldcore/ai/worker.py`, `frontend/src/App.tsx`, `frontend/src/api.ts`, and `pyproject.toml`.
3. PR #64, #62, #61 and #55 report `mergeable=false` at audit time. Their conflicts need manual resolution against a chosen integration base.
4. PR #72 is based on PR #57 and modifies `frontend/src/App.tsx`; PR #59 also modifies that file. Reconcile the UI insertion point before combining.
5. PR #1 adds/changes GitHub Actions workflows. This directly conflicts with the project's no-GitHub-Actions rule and must not be merged as-is.
6. AI Orchestrator 001 has a naming conflict: previous approved catalogue says Model Manager; PR #67 describes Central AI Coordination. Preserve both facts until the owner decides if coordination is an umbrella service or function 001.

## PR dependency matrix

| PR | Area | Head → base | Assessment |
|---:|---|---|---|
| #72 | Clickable unified tree | tree branch → #57 branch | Keep after #57; reconcile App.tsx with #59 |
| #71 | AI Orchestrator 005–008 | Orchestrator → OMEGA #70 | Rebase/decouple from OMEGA |
| #70 | OMEGA Execution | OMEGA → #69 | OMEGA chain |
| #69 | OMEGA Governance | OMEGA → #68 | OMEGA chain |
| #68 | OMEGA Decision | OMEGA → AI Orchestrator #67 | Incorrect cross-domain ancestry |
| #67 | AI Orchestrator 001 | Orchestrator → #59 | Separate registry; name conflict |
| #66 | OMEGA six-function expansion | OMEGA → #59 | Parallel OMEGA overlap |
| #65 | Kernel product | Kernel product → OMEGA Genesis #56 | Review Genesis dependency |
| #64 | Agent task ownership | Security → #59 | Conflicts reported |
| #63 | Legal/Parquet optional deps | Fix → Asia branch | Reconcile pyproject |
| #62 | Kernel capability serialization | Kernel → #59 | Conflicts reported |
| #61 | OMEGA durable task orchestration | OMEGA → #59 | Conflicts reported |
| #60 | Agent 02 assignment note | Agent → legacy integration | Preserve provenance; coordination artifact |
| #59 | OMEGA + WORLDCORE foundation | Platform → main | Large foundational PR; high collision risk |
| #58 | Component registry | Registry → main | Isolated; contract and tests required |
| #57 | Unified ecosystem registry | Registry → main | Base of PR #72 |
| #56 | OMEGA Genesis | OMEGA → legacy integration | Separate supervisor/IPC design |
| #55 | Agent fleet 11–20 | Agent → legacy integration | Conflicts reported |
| #44 | Agent fleet context | Agent → legacy integration | Small follow-up to fleet |
| #43 | Virtual agent lab | Infra → legacy integration | Review sandbox/devcontainer scope |
| #12 | Optional provider guide | Docs → legacy integration | Docs only; optional external provider |
| #11 | WORLDCORE tranche 1 | Integration → security hardening | Broad cross-cutting ancestor; reconcile selectively |
| #8 | Earning Engine stage 2 | Stage 2 → #7 | Depends on Plugin Hub foundation |
| #7 | Plugin Hub foundation | Plugin → main | Foundation for #8 |
| #6 | MFA primitives | Security → main | Crypto/security review |
| #5 | SQLite persistence fix | Fix → main | Auth/account/jurisdiction store regression |
| #3 | Tenant isolation task/PICO | Security → main | Tenant regression gate |
| #2 | Free Core compatibility | Policy → main | Preserve as product constraint |
| #1 | Enterprise kernel/SDK | Enterprise → main | EXCLUDED: adds GitHub Actions workflows |

## Submodule disposition

All 11 repositories were checked for default branch and recursive tree availability. Keep them versioned and separately owned for now; do not flatten indiscriminately.

| Component | Default branch | Initial disposition |
|---|---|---|
| GLOBALBROKERAI-WORLDCORE | main | Core source component; inspect for duplication |
| Z-klad-.0 | main | Frontend/prototype; reconcile before product UI merge |
| Pico | main | Intelligence product; connect through API |
| CLINICAL-DOCUMENTATION-INTEGRITY-LAYER | main | Specialist integrity service; keep isolated |
| zakony-ceske-republiky | main | Legal data source; keep data separate from kernel |
| cz | master | Legal data source; large 9,225-entry tree; keep separate |
| omega-metis-hyc | main | Research lab; README-only root tree at audit |
| OMEGA-METIS-HYC-SUPRACORE | main | Research lab; separate experimental runtime |
| termux-chat-bridge | main | Device bridge; explicit approval-gated interface |
| omega-world-lab | main | Research/test lab; separate from production runtime |
| omega-repair-guardian | main | Bounded repair/verification service; separate safety boundary |

Two submodules are private (legal repository and selected research/bridge repos); access and licensing must be checked before build/deployment. Tree availability does not prove tests pass.

## Recommended execution sequence

1. Freeze a clean integration base and preserve all source refs.
2. Reconcile PR #59 against the legacy integration base; do not blindly merge the broad PR #11 on top.
3. Establish separate OMEGA and AI Orchestrator namespaces and dependency roots.
4. Rebase OMEGA #68–70 so they no longer inherit AI Orchestrator #67; review #66 as a parallel OMEGA batch.
5. Rebase AI Orchestrator #67 and #71 onto the proper integration base; resolve 001 naming before final registry.
6. Resolve kernel/security overlaps (#61, #62, #64, #65) with tests for atomicity, tenant isolation, sandbox and recovery.
7. Integrate Plugin Hub #7 then #8; preserve sandbox and payment simulation boundaries.
8. Add isolated components via versioned API/contracts; keep legal archives and research repos separate.
9. Reconcile #57/#72 UI with #59 frontend and add the tree only once to the final app shell.
10. Run tests, Ruff, frontend build and security/recovery review locally; record exact commit/environment/output. Do not use GitHub Actions.
11. Only after all gates pass, propose reviewed merge to `main`.

## Validation status
- GitHub metadata, changed-file lists, ancestry and repository trees were inspected.
- No local source checkout was available through this GitHub audit operation.
- No pytest, Ruff or frontend build was run.
- Therefore all implementation branches remain unverified until local evidence is attached.
