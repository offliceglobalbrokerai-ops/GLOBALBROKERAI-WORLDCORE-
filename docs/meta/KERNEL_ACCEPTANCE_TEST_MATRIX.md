# Kernel and Intelligence Acceptance Test Matrix

**ID:** META-TEST-001  
**Version:** 1.0.0  
**Status:** Proposed test plan; no test execution claimed

## 1. Purpose

Translate the kernel integration architecture into observable tests. Tests should run locally first and avoid requiring paid external services.

## 2. Existing kernel regression areas

Retain and extend current tests for:
- valid and invalid module registration;
- duplicate module registration;
- dependency existence and activation order;
- disable/unregister dependency protection;
- explicit capability grants and revocation;
- state restoration from persistence;
- event persistence and retrieval;
- trusted PluginRuntime start/stop lifecycle;
- worker capacity, health, restart backoff and shutdown.

The list describes required coverage, not a statement that all tests currently pass.

## 3. Authorization tests

| ID | Scenario | Expected result |
|---|---|---|
| AUTH-001 | Unknown module requests capability | Deny |
| AUTH-002 | Disabled module requests capability | Deny |
| AUTH-003 | Missing module grant | Deny |
| AUTH-004 | User lacks tenant membership | Deny |
| AUTH-005 | Resource belongs to another tenant | Deny |
| AUTH-006 | Paid entitlement expired | Paid capability denied |
| AUTH-007 | Module grant exists but user lacks permission | Deny |
| AUTH-008 | High-risk action lacks approval | Require approval |

## 4. Registry and manifest tests

| ID | Scenario | Expected result |
|---|---|---|
| REG-001 | Invalid identifier | Reject |
| REG-002 | Duplicate capability | Reject |
| REG-003 | Missing dependency | Reject |
| REG-004 | Dependency cycle | Reject |
| REG-005 | Incompatible interface version | Reject activation |
| REG-006 | Manifest digest changes | New version/audit record |
| REG-007 | Revoked publisher signature | Quarantine/reject package |
| REG-008 | Manifest claims sandbox without isolation | Reject claim |

## 5. Intelligence execution tests

| ID | Scenario | Expected result |
|---|---|---|
| INT-001 | Unknown capability in model plan | No invocation |
| INT-002 | Malformed step input | Validation error |
| INT-003 | Authorization revoked before execution | Deny at execution time |
| INT-004 | Model provider timeout | Bounded fallback or typed failure |
| INT-005 | Budget exhausted | Resource limit |
| INT-006 | Human approval absent | No external side effect |
| INT-007 | One of several steps fails | Accurate partial result |
| INT-008 | User cancels pending plan | Future steps cancelled |

## 6. Event and worker tests

| ID | Scenario | Expected result |
|---|---|---|
| EVT-001 | Event persistence fails | Failure surfaced |
| EVT-002 | Duplicate event delivered | Consumer idempotent |
| EVT-003 | Unknown event version | Quarantine or explicit rejection |
| EVT-004 | Poison event | Bounded retries |
| WRK-001 | Worker exceeds capacity | Start rejected |
| WRK-002 | Worker health fails | Outcome recorded |
| WRK-003 | Restart budget exhausted | No further restart |
| WRK-004 | Host restarts with worker record | Ownership reconciled or explicitly unavailable |
| WRK-005 | Worker operation may have committed before crash | Reconcile before replay |

## 7. Security tests

- tenant isolation for API, database, cache, search and background task paths;
- object-level authorization and IDOR;
- privilege escalation and stale session;
- secret redaction;
- webhook signature and replay protection;
- request size and rate limits;
- unsafe model-generated tool instructions;
- dependency and package integrity;
- malicious plugin behavior against the documented trust boundary.

## 8. Test levels

- unit: isolated policy, registry, schema and lifecycle behavior;
- integration: kernel/store/worker interactions;
- contract: API and event compatibility;
- security: adversarial authorization and boundary tests;
- recovery: backup restore and interrupted-operation reconciliation;
- acceptance: user completes a real workflow.

## 9. Evidence format

For each run record:
- commit SHA;
- command and environment;
- test suite/version;
- start/end time;
- passed/failed/skipped counts;
- failure details;
- reviewer;
- linked artifact where available.

A test result is valid only for the commit and environment actually tested.

## 10. Release gates

Do not mark a module TESTED or VERIFIED without evidence. Do not mark the platform production-ready solely because unit tests pass. Production readiness also requires security review, monitoring, recovery exercises, deployment/rollback procedures, ownership and cost controls.
