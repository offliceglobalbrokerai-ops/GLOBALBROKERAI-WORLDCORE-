# Unified GitHub Integration — Phase 1

**Status:** integration foundation / inventory in progress  
**Integration branch:** `integration/globalbrokerai-unified-20261223`  
**Default branch:** `main`  
**Policy:** preserve all source branches and histories; do not merge unverified code.

## Purpose

This branch is the safe assembly point for GLOBALBROKERAI – WORLD CORE X. The goal is one coherent platform with independently maintainable modules, not one monolithic package or a flattened history.

The first phase creates a verified inventory and integration contract. It does not declare every branch complete and does not merge untested implementation branches.

## Integration rules

1. Preserve every existing branch and pull request until its contents are classified and integrated.
2. Keep completed, tested implementation in the platform; keep only remaining work in the unfinished-work register. Do not remove completed code to make the backlog shorter.
3. A branch is not complete merely because it exists or has a pull request.
4. Do not merge Draft PRs or code with unverified tests into the release/default branch.
5. OMEGA and AI Orchestrator are separate systems with separate function identifiers and registries.
6. Reconcile duplicate files, IDs, APIs, schemas and overlapping responsibilities before combining code.
7. No GitHub Actions; validation must run locally and its result must be recorded.
8. Keep Free Core local-first; no mandatory paid cloud, billing or external AI provider.
9. Keep source branches as recovery points until the integrated result passes regression and security review.

## Current repository snapshot

Repository: `offliceglobalbrokerai-ops/GLOBALBROKERAI-WORLDCORE-`

At the time this inventory was created:
- Default branch: `main`.
- Numerous specialist, feature, fix, audit, work, agent and integration branches exist.
- Open pull requests include integration scaffolds and specialist changes.
- Branch existence, PR openness and documentation are not proof that code is tested, production-ready or merged.
- No local pytest/Ruff run was performed as part of this inventory.

## Existing integration entry points

| Area | Branch / PR | Current classification |
|---|---|---|
| Ecosystem registry | `integration/globalbrokerai-unified-20261223`, PR #57 | Existing integration scaffold; no component histories flattened |
| WORLDCORE kernel and local Test Engine | `integration/worldcore-unification-20261222`, PR #11 | Substantial integration tranche; runtime tests and Ruff explicitly not run |
| OMEGA central control plane | `feature/omega-central-control-plane`, PR #59 | Draft integration proposal; review and validation required |
| AI Orchestrator 001 | `feature/ai-orchestrator-500-integration`, PR #67 | Draft; 500 catalog entries documented; tests not verified |
| OMEGA Decision Center | `feature/omega-decision-center-500-integration`, PR #68 | OMEGA, not AI Orchestrator function 002; Draft |
| OMEGA Governance & Security | `feature/omega-governance-security-500-pretest`, PR #69 | OMEGA, not AI Orchestrator function 003; Draft |
| OMEGA Execution & Automation | `feature/omega-execution-automation-500-pretest`, PR #70 | OMEGA, not AI Orchestrator function 004; Draft |
| AI Orchestrator 005–008 | `feature/ai-orchestrator-005-008-2000-integration`, PR #71 | Draft; 2,000 catalog operations documented; runtime tests and Ruff not verified |
| AI Orchestrator 009–012 | `feature/ai-orchestrator-009-012-2000-integration` | At inventory time points to the same commit as 005–008; no independent implementation confirmed |
| World Core registry | `feature/world-core-x-registry`, PR #58 | Draft; review required |

## Specialist workstreams

The repository contains named agent branches for these 20 workstreams. Their presence is recorded as workstream evidence only; it does not certify that their changes are merged or tested:

1. Coordination
2. Kernel security
3. Free Core database
4. AI Orchestrator
5. AI Personal X
6. Plugin Hub
7. PICO analytics
8. Jurisdictions
9. Business OS
10. Global readiness
11. Identity and account
12. Workspace collaboration
13. Files and storage
14. API developer platform
15. Frontend design system
16. Billing and entitlements
17. Provider marketplace
18. Education and work
19. Communications and notifications
20. QA, release and observability

## Target platform boundaries

- **OMEGA:** central governance, coordination, safety and system-level control.
- **AI Orchestrator:** model, agent, task, workflow, scheduling, plugin routing, memory, tool execution, validation and recovery capabilities.
- **WORLDCORE Kernel:** bounded local runtime, capability enforcement, persistence and system interfaces.
- **Product modules:** AI Personal X, Business OS, Plugin Hub, PICO, identity, workspace, storage, marketplace, education, commerce and communications.
- **Shared platform services:** identity contracts, tenant context, permissions, API conventions, event/audit contracts, configuration, localization, licensing and observability.

Each module must remain independently testable and connect through explicit versioned interfaces.

## Completion gates

A module may be moved to **integrated / verified** only after:
- source and ownership are identified;
- duplicate and conflicting IDs are resolved;
- public interfaces and dependencies are documented;
- focused tests pass locally;
- Ruff or the applicable static checks pass;
- relevant full-suite regression tests pass;
- tenant isolation, permissions, data handling and failure recovery are reviewed;
- the integration commit and evidence are recorded.

Until then use one of these states: **inventory**, **in progress**, **blocked**, **awaiting validation**, **integrated / verified**.

## Immediate next work

1. Inventory all branches and open PRs, including agent, work, fix, audit and integration branches.
2. Compare each candidate against the integration branch and identify unique changes, duplicates and dependencies.
3. Integrate in dependency order, preserving each source branch.
4. Keep a separate unfinished-work register containing only outstanding tasks and blockers.
5. Do not merge the integration branch to `main` until the completion gates pass.
