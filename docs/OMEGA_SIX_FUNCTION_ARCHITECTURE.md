# OMEGA six-function hierarchy

OMEGA is represented as one validated hierarchy with six main functions and
exactly 100 uniquely identified subfunctions under each function (600 total).

| Function | Stable ID | Responsibility |
|---|---|---|
| 001 PICO–OMEGA Central Brain | `pico.omega.central_brain` | Central command, routing and coordination |
| 002 Decision & Approval Center | `omega.decision_center` | Analysis, evaluation and approval workflow |
| 003 Governance & Security Control Center | `omega.governance_security_center` | Governance, policy and security controls |
| 004 Execution & Operations Control Center | `omega.execution_operations_center` | Task lifecycle and operational coordination |
| 005 Evidence & Subfunction Control Center | `omega.evidence_subfunction_control_center` | Registration, lifecycle evidence, audit and reconciliation |
| 006 Intelligence & Evolution Center | `omega.intelligence_evolution_center` | Knowledge, learning, research, simulation and improvement proposals |

## Dependency and authority rules

- Function 001 coordinates the hierarchy; it does not bypass specialist controls.
- Function 002 evaluates proposals and approval requirements.
- Function 003 remains authoritative for governance and security policy.
- Function 004 manages authorized task lifecycle; registered tasks do not imply arbitrary execution.
- Function 005 synchronizes and records all 600 subfunctions and their lifecycle evidence.
- Function 006 is adapter-gated and proposal-only. It cannot change production state,
  permissions, security policy or execute an operational change.
- An intelligence proposal must be reviewed through 002 and 003, recorded by 005,
  and only then may an approved operation be coordinated by 004.

## Runtime and API

- `GET /omega/functions` returns the complete six-function hierarchy.
- `GET /omega/functions/{function_id}/subfunctions` returns one function and its 100 subfunctions.
- `GET /omega/intelligence/capabilities` reports function 006 capability readiness.
- `POST /omega/intelligence/subfunctions/{function_id}/request` records a request.
  Until a reviewed handler is attached, the response is `adapter_required` and no
  execution or mutation takes place.

The registry and parent/dependency graph are validated at OMEGA initialization.
The evidence store synchronizes all six registries (600 entries). This is
structural integration; it does not claim that all 600 capabilities have native
runtime implementations or that the platform is production-certified.
