# PROPULSIVE CORE 1 — Architecture and verified work register

**Status date:** 2026-12-21  
**Target branch:** `feature/asia-world-core-x`  
**Purpose:** Preserve the agreed CORE 1 architecture, record what has already been defined, and separate conversation-level architecture from code that is actually present in the repository.

## 1. Scope and preservation rule

CORE 1 is named **PROPULSIVE CORE 1 — AI ORCHESTRATOR TECHNOLOGY**.

The agreed top-level structure is A1–A10. Keep these identifiers and names stable. Do not merge, rename, replace, or redesign the ten parts while completing their details. CORE 2 work is paused while CORE 1 is inventoried and completed.

The intended interface is a genuinely navigable branching tree:
- selecting a CORE 1 item opens that item's own menu/detail;
- each next selection expands under the currently selected branch;
- the selected path remains visible and the user can navigate back to its parent;
- every displayed item must lead to a defined detail view, not merely change a price or act as a decorative card.

A clickable design/specification is not the same as a working implemented UI. A component is marked implemented only after its repository code and relevant tests have been inspected and verified.

## 2. Agreed top-level architecture

| ID | Name | Conversation-level definition |
|---|---|---|
| A1 | AI ORCHESTRATOR TECHNOLOGY | Orchestration of AI requests, models, tasks, agents, context, workflows and outputs. |
| A2 | CORE API | Core service/API boundary and communication contracts. |
| A3 | MODULE CONNECT | Module registration, connection and integration boundary. |
| A4 | CORE SECURITY | Security controls and permission boundaries. |
| A5 | RESOURCE ENGINE | Resource allocation and usage control. |
| A6 | CORE MONITOR | Runtime health, telemetry and monitoring. |
| A7 | DEVELOPER INTERFACE | Developer-facing control and integration interface. |
| A8 | CORE GOVERNANCE | Policies, approvals, governance records and oversight. |
| A9 | CORE DATA ENGINE | Structured data handling and data lifecycle. |
| A10 | CORE EVENT ENGINE | Event creation, delivery, subscription and traceability. |

## 3. A1 — AI ORCHESTRATOR TECHNOLOGY

A1 has 14 defined subsections:

1. AI Orchestrator Engine
2. Model Registry
3. External AI Models
4. Model Selection
5. Model Routing
6. Task Orchestration
7. Multi-Agent Coordination
8. Prompt Management
9. Context Management
10. AI Workflow Engine
11. Output Validation
12. Fallback & Recovery
13. AI Cost Optimization
14. AI Performance Monitor

### A1.1 — AI ORCHESTRATOR ENGINE

The recorded detailed branch for A1.1 contains these 14 functional areas:

1. Request Intake Engine
2. Task Classification Engine
3. Task Planning Engine
4. Model Selection Engine
5. Model Routing Engine
6. Context & Prompt Engine
7. Execution Engine
8. Multi-Model Coordination Engine
9. Output Validation Engine
10. Fallback & Recovery Engine
11. Cost & Usage Control Engine
12. Monitor & Telemetry Engine
13. Policy & Permission Gate
14. Result Delivery Engine

These are the existing architecture decisions to preserve. The remaining A1 work is to give each area its concrete components, settings, input/output contracts, validation rules, error states, permissions, monitoring and tests, then connect it to the navigable UI.

## 4. A2–A10 — recorded expansion level

The earlier architecture work recorded the following number of immediate subsections for each part:

| Part | Name | Immediate subsections recorded |
|---|---|---:|
| A2 | CORE API | 12 |
| A3 | MODULE CONNECT | 10 |
| A4 | CORE SECURITY | 11 |
| A5 | RESOURCE ENGINE | 10 |
| A6 | CORE MONITOR | 12 |
| A7 | DEVELOPER INTERFACE | 10 |
| A8 | CORE GOVERNANCE | 11 |
| A9 | CORE DATA ENGINE | 11 |
| A10 | CORE EVENT ENGINE | 11 |

The exact names and deeper details of these A2–A10 subsections must be recovered from the original design conversation or existing project artifacts before implementation. This register deliberately does not invent missing names. The previously recorded counts are a planning record, not proof that all nodes exist in GitHub.

## 5. What is already present in the GitHub project

The repository's current `main` documentation describes existing platform capabilities and engineering estimates. These are related foundations, but they must not be mistaken for completion of the full A1–A10 PROPULSIVE CORE 1 architecture.

The current roadmap records:
- AI Orchestrator implementation estimate: **68%**. The roadmap cites a provider-neutral model contract, explicit routing, optional Ollama adapter, atomic task claims, reusable worker, synchronous API execution and local worker CLI. It lists crash leases, cancellation, streaming, retries and live Ollama tests as remaining work.
- WORLDCORE Kernel implementation estimate: **99%**, with external OS sandbox enforcement and independent security review remaining.
- Plugin Engine implementation estimate: **60%**.
- WORLDCORE IDE implementation estimate: **35%**; it is a React/TypeScript dashboard, not yet a full source editor or terminal.
- Database/API implementation estimate: **70%**.
- The roadmap says these percentages are engineering estimates, not test-pass rates or production-readiness claims.

Repository references:
- `README.md`
- `docs/ROADMAP.md`
- `docs/ARCHITECTURE.md`
- `docs/WORLDCORE_IDE.md`

The estimates above are quoted as the repository's recorded estimates; they are not independently recalculated in this document. The roadmap also contains references to GitHub Actions. The project owner's instruction is **not to use or trigger GitHub Actions** for this CORE 1 work. Verification should be performed locally and documented with the exact command, environment and result.

## 6. Work already defined in conversation versus work verified in code

| Work item | Current evidence/status |
|---|---|
| CORE 1 name and A1–A10 identifiers | Defined in the design conversation. |
| A1–A10 top-level names | Defined in the design conversation. |
| A1.1–A1.14 subsection names | Defined in the design conversation. |
| A1.1's 14 functional areas | Defined in the design conversation. |
| A2–A10 immediate subsection counts | Recorded in the design conversation; exact labels need recovery. |
| Clickable branching-tree behavior | Explicit user requirement; do not claim complete implementation without UI code and interaction tests. |
| Full detailed specification for every A1–A10 branch | Not yet verified complete. |
| Full CORE 1 UI implementation | Not verified by this document. |
| Full CORE 1 integration and acceptance tests | Not verified by this document. |

## 7. Completion standard for each CORE 1 branch

A branch is complete only when all applicable items below are documented and verified:

1. Stable ID and name.
2. Purpose and explicit responsibility boundary.
3. Parent/child navigation and clickable detail screen.
4. Inputs, outputs and versioned data contracts.
5. Internal components and settings.
6. State model and lifecycle transitions.
7. Permission checks and security boundaries.
8. Error handling, recovery and rollback behavior.
9. Monitoring, audit and traceability.
10. Unit, integration and UI interaction tests.
11. Local test evidence and known limitations.
12. Links to the corresponding source files and documentation.

## 8. Required build order

1. Preserve and inventory the existing CORE 1 repository code and design decisions.
2. Recover the exact A2–A10 subsection names; do not invent replacements.
3. Complete A1's detailed specification and clickable branches.
4. Complete A2, then A3, through A10, preserving the agreed identifiers.
5. Implement the clickable navigation and each branch's actual detail screens.
6. Connect the modules through explicit, versioned interfaces.
7. Run local tests only; do not invoke GitHub Actions.
8. Update this register with verified files, test commands, results and remaining blockers.

**No claim of completion, percentage, production readiness or TOP-1 quality is valid without corresponding implementation evidence and tests.**


## 9. Five-level explorer baseline — 2026-12-21

Committed on `feature/asia-world-core-x`:
- `docs/PROPULSIVE_CORE_1_LEVEL_5_SPEC.md` — hierarchy contract, preserved A1 names, settings/detail requirements and UI acceptance criteria.
- `frontend/src/Core1Explorer.tsx` — React navigation for CORE 1 → A1–A10 and the A1 tree; A1.1 expands through the fifth identifier level.
- `frontend/src/App.tsx` — mounts the explorer in the IDE dashboard.
- `frontend/src/styles.css` — responsive explorer styling.

The A1.1 branch retains the fourteen recorded functional-area names. Lower-level operational labels and settings are a first implementation proposal. A2–A10 display their preserved top-level identities but do not yet expose invented child names.

**Verification status:** GitHub file writes succeeded. A local TypeScript production build and UI interaction tests have not been run in this tool session. Do not mark the explorer production-verified until those local checks pass. No GitHub Actions workflow was intentionally triggered.
