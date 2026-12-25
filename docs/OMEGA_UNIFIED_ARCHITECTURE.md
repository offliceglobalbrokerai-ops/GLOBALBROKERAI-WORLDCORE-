# OMEGA — Unified Central Brain

## Canonical structure

OMEGA has one supervisory control root and ten separately named, first-class main functions. The ten functions are not merely labels or internal capability domains; each owns 100 independently identified subfunctions and has its own registry and runtime.
The canonical implementation is `worldcore.omega.OmegaControlPlane`, which owns one
validated `OmegaMainFunctionRegistry`, all ten specialist registries, their runtimes,
and the shared evidence/audit integration.

The currently integrated hierarchy on this branch is **10 main functions × 100
subfunctions = 1,000 registered subfunctions**. This describes the committed
registry scope, not a claim that every capability is independently production-ready.
Do not silently expand this count to 12/1,200: functions 011 and 012 require a separately
approved purpose and implementation plan before they are added.

## The ten main functions

| Domain ID | Internal capability domain | Responsibility |
|---|---|---|
| 001 | PICO – OMEGA Central Brain | Central request intake, routing and coordination |
| 002 | OMEGA – Decision & Approval Center | Decision analysis, approval cases and review gates |
| 003 | OMEGA Governance & Security Control Center | Governance, policy inspection, security controls and audit |
| 004 | OMEGA Execution & Operations Control Center | Authorized task lifecycle and operational coordination |
| 005 | OMEGA Evidence & Subfunction Control Center | Registration, lifecycle evidence, history, synchronization and reconciliation |
| 006 | OMEGA Intelligence & Evolution Center | Local intelligence, analysis and reviewable improvement proposals |
| 007 | OMEGA Autonomous Agent & Workforce Center | Agent/workforce inventory, diagnostics and coordination visibility |
| 008 | OMEGA Resource & Infrastructure Center | Local resource inventory and infrastructure diagnostics |
| 009 | OMEGA Integration & Communication Center | Integration contracts and communication capability inventory |
| 010 | OMEGA Predictive Coordination & Adaptive Optimization Center | Bounded prediction, risk/capacity analysis and approval-gated optimization proposals |

Each of the ten main functions owns exactly 100 stable subfunction IDs ending in `.001` through
`.100`. The main registry validates parent uniqueness, child count, global ID/name
uniqueness and dependency references.

## Single authority and execution flow

1. The Central Brain receives and routes a bounded request.
2. Decision & Approval evaluates decision requirements and records approval state.
3. Governance & Security remains authoritative for policy and security controls.
4. Execution & Operations coordinates only explicitly authorized work.
5. Evidence & Subfunction Control records registry state, lifecycle evidence and audit history.
6. Intelligence, Workforce, Resource, Integration and Predictive functions provide
   their specialist capabilities through their registered runtimes.
7. High-risk, external, financial, permission-changing or production-changing work
   remains behind explicit authorization and human approval gates.

No specialist runtime may bypass governance, grant itself capabilities, or treat a
catalog entry as permission to execute. Read-only and proposal-only behavior must
remain explicitly reported as such.

## Canonical implementation points

- Supervisory root and main control plane: `worldcore/omega.py` — `OmegaControlPlane`
- Unified hierarchy: `worldcore/omega_main_function_registry.py` — one root, ten first-class main functions, 1,000 subfunctions
- Specialist registries: `worldcore/omega_*_function_registry.py`
- Specialist runtimes: `worldcore/omega_*_function.py`
- Shared control-plane API and integration: `worldcore/app.py`
- OMEGA operator panels: `frontend/src/OmegaPanel.tsx`,
  `frontend/src/OmegaCoordinationPanel.tsx`, `frontend/src/OmegaAuditPanel.tsx`
- Full hierarchy/runtime validation: `tests/test_omega_full_system_validation.py`

The unified dispatcher `execute_main_function_subfunction` routes every registered subfunction to its owning native runtime. The API exposes the unified function hierarchy and specialist operations through
the OMEGA control-plane routes documented in `docs/OMEGA_CONTROL_PLANE.md`.

## Verification requirements

Run the full OMEGA suite from the repository root:

```bash
python -m pytest -q tests/test_omega*.py
```

Then run the full project verification entry point:

```bash
bash scripts/verify_local.sh
```

A successful registry validation proves structural consistency only. A successful
dispatch smoke test proves the registered route can execute its bounded test
contract; it does not prove a distinct advanced algorithm, external provider
connectivity, production mutation authority, deployment readiness or certification.
The latest ten-function/1,000-subfunction change must pass the above tests before
this PR is merged. No GitHub Actions are required for this verification.
