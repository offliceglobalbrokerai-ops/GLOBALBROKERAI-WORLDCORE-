# 002. OMEGA Decision Center

## Main function
002. OMEGA Decision Center exposes 500 stable capabilities (002.001–002.500) in 25 domain groups of 20. The catalog is registered as a separate 500-capability runtime; it does not overwrite the pre-existing OMEGA Decision Center registry of 100 subfunctions.

## Runtime and integration
- OmegaDecisionCenter binds one handler to every catalog entry.
- OmegaControlPlane exposes the runtime through list_orchestrator_decision_capabilities, execute_orchestrator_decision_capability, and execute_orchestrator_decision_chain.
- The live AI Orchestrator CentralCoordinationRuntime exposes list_decision_center_capabilities, execute_decision_center_capability, and execute_decision_center_chain; calls route through CapabilityExecutionRuntime into OMEGA.
- SQLite persists tenant-scoped case state, revision numbers, and append-only execution evidence.
- Every execution routes to one of 25 group-specific execution paths: intake, data quality, problem analysis, goals, options, evaluation, risk, scenarios, finance, operations, governance, collaboration, explanations, approvals, planning, monitoring, change control, audit, learning, integrations, automation, exceptions, user views, reliability, and quality.
- The evaluation group uses the existing deterministic OmegaDecisionEngine.
- Audit capabilities read the persisted event stream and verify its SHA-256 hash chain.
- Stale writes are rejected by expected-revision checks; the runtime automatically uses the revision read before evaluation when callers omit one. Tenant and case IDs scope state reads and writes.

## Approval and execution safety
Trusted approval adapters are injected through OMEGA with:

```python
omega.bind_decision_center_services({
    "approval_identity_provider": approval_identity_provider,
})
```

The adapter's verify_approval(payload) result must attest verified=true, approver_id, the exact omega:approval:<action> scope, the same approval_case_id, and the same action.
- Caller-supplied flags such as authorized=true or _identity_verified=true do not authorize an approval.
- Approval and rejection require a bound approval_identity_provider.verify_approval adapter returning a verified identity, the exact omega:approval:<action> scope, the same approval_case_id, and the same action. Approvals cannot be replayed across cases or actions.
- Execution planning remains blocked until the exact approval_case_id from a verified approval is supplied for the same tenant/case.
- A material change invalidates the previous approval and blocks further planning until reapproval.
- Chain execution validates every requested capability ID and tenant/case scope before the first write. Each successful step is committed separately; a later runtime failure does not roll back earlier completed steps.
- Nested credentials and runtime-reserved underscore fields are removed or redacted before decision processing, persistence, and evidence recording.
- The runtime creates recommendations, records, and plans; it does not invoke external integrations or execute real-world actions. execution_authorized remains false.

## Python API
```python
from worldcore.kernel import Kernel
from worldcore.omega import OmegaControlPlane

kernel = Kernel('worldcore.sqlite3')
omega = OmegaControlPlane(kernel)
capabilities = omega.list_orchestrator_decision_capabilities()
result = omega.execute_orchestrator_decision_capability(
    '002.001',
    {'subject': 'Evaluate a release', 'owner': 'operator', 'source': 'api'},
    tenant_id='account-123',
    case_id='release-2026-01',
)
```

A multi-step chain can be executed with execute_orchestrator_decision_chain([...], payload, tenant_id, case_id). Each step receives the previous result as previous_result.

## Verification
Run locally, without GitHub Actions:

```bash
python -m pytest tests/test_omega_decision_center.py
python -m pytest tests/test_omega_decision_function.py
python -m pytest tests/test_ai_decision_center_bridge.py
python -m pytest tests/test_ai_orchestrator_500.py
ruff check worldcore/omega.py worldcore/omega_decision_center.py worldcore/omega_decision_capabilities.py worldcore/ai/capability_runtime.py worldcore/ai/central_coordination.py tests/test_omega_decision_center.py tests/test_ai_decision_center_bridge.py
```

The pre-test suite includes representative execution coverage for all 25 domain groups, plus approval invalidation, credential redaction, tenant isolation, optimistic revisions, and the live AI Orchestrator bridge. It does not yet prove 500 individually unique business algorithms; each catalog entry is bound to the appropriate group execution path.

The domain engines perform deterministic, group-specific calculations and validation. This is not a claim that external integrations, production identity infrastructure, real-world execution adapters, or every possible domain rule are complete. Those require separately bound services and deployment-level verification.