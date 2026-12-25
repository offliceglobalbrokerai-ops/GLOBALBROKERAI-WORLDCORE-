from datetime import datetime, timedelta, timezone
import asyncio

import pytest

from worldcore.platform_bridge import (
    GovernedOrchestratorBridge,
    SQLiteIdempotencyClaimStore,
)
from worldcore.platform_contracts import ContractValidationError, ScopedModuleRequest


class FakePolicy:
    def __init__(self, allowed: bool = True) -> None:
        self.allowed = allowed
        self.calls = []

    def is_allowed(self, module_id: str, capability: str) -> bool:
        self.calls.append((module_id, capability))
        return self.allowed


class FakeKernel:
    def __init__(self, allowed: bool = True) -> None:
        self.policy = FakePolicy(allowed)
        self.events = []

    def record_event(self, name, payload, *, actor_id):
        event = {"name": name, "payload": payload, "actor_id": actor_id}
        self.events.append(event)
        return event


class FakeOmega:
    def __init__(self, allowed: bool = True) -> None:
        self.kernel = FakeKernel(allowed)


class FakeRuntime:
    def __init__(self) -> None:
        self.calls = []

    def execute(self, subfunction_id, *, action, payload):
        self.calls.append((subfunction_id, action, payload))
        return {"accepted": True, "tenant_id": payload["tenant_id"]}


def make_request(**overrides) -> ScopedModuleRequest:
    now = datetime.now(timezone.utc)
    values = {
        "request_id": "req-bridge-1",
        "correlation_id": "corr-bridge-1",
        "principal_id": "user-1",
        "tenant_id": "tenant-A",
        "workspace_id": "workspace-A",
        "caller_module_id": "worldcore.frontend",
        "caller_module_version": "1.0.0",
        "target_module_id": "worldcore.ai.orchestrator",
        "contract_version": "1.0.0",
        "operation": "run",
        "capability": "ai.orchestrator.dispatch",
        "created_at": now,
        "expires_at": now + timedelta(minutes=2),
        "payload": {"prompt": "run bounded task"},
        "idempotency_key": "idem-bridge-1",
    }
    values.update(overrides)
    return ScopedModuleRequest(**values)


def make_bridge(*, policy_allowed=True, principal_allowed=True):
    omega = FakeOmega(policy_allowed)
    runtime = FakeRuntime()
    authorizer_calls = []
    idempotency_calls = []

    def authorize(principal_id, tenant_id, workspace_id, operation):
        authorizer_calls.append((principal_id, tenant_id, workspace_id, operation))
        return principal_allowed

    def claim_idempotency(tenant_id, key):
        idempotency_calls.append((tenant_id, key))
        return True

    bridge = GovernedOrchestratorBridge(
        omega, runtime, authorize, claim_idempotency
    )
    return bridge, omega, runtime, authorizer_calls, idempotency_calls


def test_bridge_dispatches_only_after_policy_and_principal_authorization():
    bridge, omega, runtime, authorizer_calls, idempotency_calls = make_bridge()
    result = bridge.dispatch(make_request(), subfunction_id="001.001", action="run")

    assert result == {"accepted": True, "tenant_id": "tenant-A"}
    assert omega.kernel.policy.calls == [
        ("worldcore.frontend", "ai.orchestrator.dispatch")
    ]
    assert authorizer_calls == [
        ("user-1", "tenant-A", "workspace-A", "run")
    ]
    assert runtime.calls == [
        ("001.001", "run", {"prompt": "run bounded task", "tenant_id": "tenant-A"})
    ]
    assert idempotency_calls == [("tenant-A", "idem-bridge-1")]
    assert len(omega.kernel.events) == 1
    assert omega.kernel.events[0]["name"] == "platform.ai_orchestrator.dispatch.requested"
    assert "prompt" not in omega.kernel.events[0]["payload"]


def test_bridge_denies_when_omega_capability_is_not_granted():
    bridge, omega, runtime, authorizer_calls, _ = make_bridge(policy_allowed=False)
    with pytest.raises(PermissionError, match="OMEGA kernel policy denied"):
        bridge.dispatch(make_request(), subfunction_id="001.001", action="run")

    assert runtime.calls == []
    assert authorizer_calls == []
    assert omega.kernel.events == []


def test_bridge_denies_when_principal_is_not_authorized():
    bridge, omega, runtime, _, _ = make_bridge(principal_allowed=False)
    with pytest.raises(PermissionError, match="principal is not authorized"):
        bridge.dispatch(make_request(), subfunction_id="001.001", action="run")

    assert runtime.calls == []
    assert omega.kernel.events == []


def test_bridge_rejects_tenant_scope_mismatch_before_dispatch():
    bridge, omega, runtime, _, _ = make_bridge()
    request = make_request(payload={"tenant_id": "tenant-B"})
    with pytest.raises(ContractValidationError, match="does not match"):
        bridge.dispatch(request, subfunction_id="001.001", action="run")

    assert runtime.calls == []
    assert omega.kernel.events == []


def test_bridge_rejects_missing_tenant_scope():
    bridge, omega, runtime, _, _ = make_bridge()
    with pytest.raises(ContractValidationError, match="tenant scope is required"):
        bridge.dispatch(
            make_request(tenant_id=None), subfunction_id="001.001", action="run"
        )

    assert runtime.calls == []
    assert omega.kernel.events == []


def test_bridge_rejects_wrong_target_and_operation():
    bridge, _, runtime, _, _ = make_bridge()
    with pytest.raises(ContractValidationError, match="target"):
        bridge.dispatch(
            make_request(target_module_id="worldcore.omega"),
            subfunction_id="001.001",
            action="run",
        )
    with pytest.raises(ContractValidationError, match="must match"):
        bridge.dispatch(make_request(), subfunction_id="001.001", action="inspect")

    assert runtime.calls == []


def test_bridge_requires_an_authorization_callback():
    with pytest.raises(ValueError, match="principal_authorizer"):
        GovernedOrchestratorBridge(FakeOmega(), FakeRuntime(), None, lambda _t, _k: True)



def test_bridge_rejects_reused_or_unavailable_idempotency_claim():
    omega = FakeOmega()
    runtime = FakeRuntime()
    bridge = GovernedOrchestratorBridge(
        omega,
        runtime,
        lambda _principal, _tenant, _workspace, _operation: True,
        lambda _tenant, _key: False,
    )
    with pytest.raises(PermissionError, match="idempotency key"):
        bridge.dispatch(make_request(), subfunction_id="001.001", action="run")

    assert runtime.calls == []
    assert omega.kernel.events == []


def test_bridge_requires_idempotency_key():
    bridge, _, runtime, _, _ = make_bridge()
    with pytest.raises(ContractValidationError, match="idempotency_key is required"):
        bridge.dispatch(
            make_request(idempotency_key=None),
            subfunction_id="001.001",
            action="run",
        )
    assert runtime.calls == []



def test_sqlite_idempotency_claim_is_atomic_and_persistent(tmp_path):
    path = tmp_path / "idempotency.sqlite3"
    first = SQLiteIdempotencyClaimStore(str(path))
    assert first.claim("tenant-A", "request-1") is True
    assert first.claim("tenant-A", "request-1") is False
    first.close()

    second = SQLiteIdempotencyClaimStore(str(path))
    assert second.claim("tenant-A", "request-1") is False
    assert second.claim("tenant-B", "request-1") is True
    second.close()


def test_bridge_async_dispatch_uses_same_policy_and_scope_gates():
    class AsyncRuntime(FakeRuntime):
        async def execute_async(self, subfunction_id, *, action, payload):
            self.calls.append((subfunction_id, action, payload))
            return {"accepted": True, "tenant_id": payload["tenant_id"]}

    omega = FakeOmega()
    runtime = AsyncRuntime()
    bridge = GovernedOrchestratorBridge(
        omega,
        runtime,
        lambda _principal, _tenant, _workspace, _operation: True,
        lambda _tenant, _key: True,
    )
    result = asyncio.run(
        bridge.dispatch_async(
            make_request(),
            subfunction_id="001.001",
            action="run",
        )
    )
    assert result == {"accepted": True, "tenant_id": "tenant-A"}
    assert runtime.calls[0][2]["tenant_id"] == "tenant-A"
    assert len(omega.kernel.events) == 1
