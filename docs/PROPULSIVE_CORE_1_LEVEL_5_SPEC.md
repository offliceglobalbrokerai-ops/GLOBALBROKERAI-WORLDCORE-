# PROPULSIVE CORE 1 — Five-level clickable architecture

**Branch:** `feature/asia-world-core-x`  
**Status:** architecture and UI implementation baseline; local build/test still required.

## Hierarchy contract

CORE 1 contains ten fixed top-level parts A1–A10. The identifiers and agreed names are preserved. A1 is AI ORCHESTRATOR TECHNOLOGY and contains fourteen immediate subsections A1.1–A1.14.

Navigation is hierarchical, not a flat list:
1. CORE 1 → A1–A10.
2. A1 → A1.1–A1.14.
3. A1.x → its functional areas.
4. Functional area → components/operations.
5. Component/operation → concrete settings and executable responsibilities.

Every menu selection must open a child menu or a terminal detail. Every node has a stable ID, name, purpose, inputs, outputs, validation/security rules, dependencies and verification expectations. A node without children is a terminal detail, not a dead click.

## Preserved A1 subsections

1. A1.1 AI Orchestrator Engine
2. A1.2 Model Registry
3. A1.3 External AI Models
4. A1.4 Model Selection
5. A1.5 Model Routing
6. A1.6 Task Orchestration
7. A1.7 Multi-Agent Coordination
8. A1.8 Prompt Management
9. A1.9 Context Management
10. A1.10 AI Workflow Engine
11. A1.11 Output Validation
12. A1.12 Fallback & Recovery
13. A1.13 AI Cost Optimization
14. A1.14 AI Performance Monitor

## Preserved A1.1 functional areas

A1.1 retains the fourteen already recorded areas: Request Intake Engine; Task Classification Engine; Task Planning Engine; Model Selection Engine; Model Routing Engine; Context & Prompt Engine; Execution Engine; Multi-Model Coordination Engine; Output Validation Engine; Fallback & Recovery Engine; Cost & Usage Control Engine; Monitor & Telemetry Engine; Policy & Permission Gate; Result Delivery Engine.

## Five-level rule

Example path: `A1 → A1.1 → A1.1.1 → A1.1.1.1 → A1.1.1.1.1`.

The five-level explorer uses the existing A1/A1.1 naming decisions and adds a first detailed breakdown for the next levels. Added lower-level labels are implementation design proposals, not claims that they were part of the earlier original specification. They remain versioned and reviewable.

## User settings and per-node detail

Every selected node exposes:
- Purpose and responsibility boundary
- Inputs and outputs
- User/operator settings where applicable
- Validation and permission rules
- Dependencies and hand-off
- Error/recovery behavior
- Monitoring/audit evidence
- Acceptance tests

Settings are explicit and safe by default. Credentials are never stored in the tree or committed. Provider use, network access, paid services and external execution require explicit configuration/authorization.

## UI acceptance criteria

- Selecting a node opens its child menu or detail.
- Breadcrumb path shows the full selected hierarchy.
- Back navigation returns to the parent without losing the tree.
- Each menu entry is keyboard-accessible and has a stable ID.
- Every leaf displays a detail, not a dead-end button.
- Responsive layout works on mobile and desktop.
- No GitHub Actions workflow is triggered by this change; verification is local only.

## Implementation boundary

The React explorer is a navigable architecture/specification interface. It does not claim that every described engine or setting is already implemented in the runtime. Runtime completion requires separate source implementation, tests and evidence.
