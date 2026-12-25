# GLOBALBROKERAI – WORLD CORE X: Unified Platform Tree

**Status:** live GitHub inventory baseline; source integration not yet complete  
**Integration branch:** `integration/worldcore-unified-tree-20261225`  
**Inventory date:** 2026-12-25

## Current GitHub snapshot
- **183 branches** discovered across two complete API pages.
- **28 open pull requests** inventoried.
- **11 Git submodules** point to separately versioned component repositories.
- Main branch tree: 199 entries; not truncated.
- Main branch remains unchanged by this inventory.
- No local pytest/Ruff tests were executed in this operation.

## Root tree
```text
GLOBALBROKERAI-WORLDCORE
├── 00_CONTROL_CENTER
│   ├── Unified Registry / Branch & PR Inventory / Dependency Map
│   └── Completion Evidence / Unfinished Work Register
├── 01_OMEGA_CENTRAL_BRAIN
│   ├── Central Control Plane
│   ├── Decision Center
│   ├── Governance & Security
│   ├── Execution & Automation
│   └── Evidence & Subfunction Control
├── 02_AI_ORCHESTRATOR (16 × 500 = 8,000 target)
│   ├── 001 Model Manager — 500 (name conflict requires resolution)
│   ├── 002 Agent Manager — 500
│   ├── 003 Task Manager — 500
│   ├── 004 Workflow Engine — 500
│   ├── 005 Scheduler — 500
│   ├── 006 Plugin Router — 500
│   ├── 007 Memory Manager — 500
│   ├── 008 Tool Execution — 500
│   └── 009–016 — authoritative names and code mapping required
├── 03_WORLDCORE_KERNEL
│   ├── Runtime & Lifecycle / Capability Registry
│   ├── Kernel Store & Migrations / Health & Recovery
│   └── OS & Device Adapters
├── 04_SECURITY_GOVERNANCE
│   ├── Identity & Authentication / Tenant Isolation
│   ├── Permissions & Policy / Audit & Evidence / Sandbox
├── 05_PRODUCT_MODULES
│   ├── AI Personal X / Business OS / Plugin Hub
│   ├── PICO Intelligence / Workspace & Collaboration
│   └── Education & Work / Marketplace / Communications
├── 06_GLOBAL_SERVICES
│   ├── Accounts & Organizations / Jurisdictions & Localization
│   ├── Currencies & Markets / Payments & Entitlements
│   └── Storage, Cloud & Data
├── 07_INTERFACES
│   ├── Public API & SDK / Frontend & Design System
│   └── Termux, Desktop, Server Bridges & Integrations
├── 08_QUALITY_OPERATIONS
│   ├── Unit, Integration, Regression & Security Tests
│   ├── Diagnostics, Observability, Install & Recovery
│   └── Release Evidence
└── 09_COMPONENT_REPOSITORIES
    └── Preserved Git submodules (see JSON inventory)
```

## Completion states
| State | Meaning |
|---|---|
| VERIFIED | Implemented and locally validated; evidence and commit recorded |
| AWAITING VALIDATION | Code exists; required tests/checks not yet evidenced |
| IN PROGRESS | Partial implementation exists |
| BLOCKED | Known dependency, defect or security issue prevents integration |
| PLANNED | No implementation confirmed |
| INVENTORY ONLY | Source discovered; not yet integrated or validated |

## Integration rules
1. Keep all source branches, PRs and component repositories as recovery points.
2. Reconcile dependencies, overlapping files, API/schema contracts and duplicate IDs before merging code.
3. Keep OMEGA and AI Orchestrator namespaces and registries separate.
4. Keep Free Core local-first; no mandatory billing, cloud, external AI or remote license check.
5. No GitHub Actions. Run validation locally and record exact command, environment, commit and result.
6. Do not delete completed code; unfinished-work register contains only outstanding tasks.
7. Do not merge to `main` until integration, regression, tenant-isolation, security and recovery gates pass.

## Source inventory
The complete machine-readable snapshot is `docs/UNIFIED_PLATFORM_INVENTORY.json`. Every discovered branch, open PR and component submodule is recorded with its SHA and provisional classification. Classification is a navigation hint, not proof of completion.

## First integration sequence
1. Reconcile branch and PR records into dependency groups.
2. Inspect all component repositories and record their default branches, commits and ownership.
3. Select non-conflicting integration batches in dependency order.
4. Bring code into the monorepo while preserving source commit/PR provenance; keep standalone components as versioned modules where flattening is unsafe.
5. Run local tests and security checks without GitHub Actions.
6. Update each tree node with exact file paths, source refs, tests and completion evidence.
7. Only then propose a reviewed merge to `main`.

## Unresolved naming conflict
PR #67 calls AI Orchestrator 001 “Central AI Coordination”, while the previously approved catalogue calls it “Model Manager”. Do not silently rename either. Resolve whether coordination is an umbrella capability or function 001 before freezing IDs.
