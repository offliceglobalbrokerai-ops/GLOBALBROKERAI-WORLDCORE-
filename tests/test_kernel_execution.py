"""Fail-closed kernel execution gateway tests."""
import sys

import pytest

from worldcore.kernel import Kernel
from worldcore.kernel.permissions import ModulePermissionService, ModulePermissionStore
from worldcore.kernel.policy import CentralPolicyDecisionService, PolicyStore
from worldcore.kernel.security_audit import SecurityAuditStore
from worldcore.kernel.execution import ExecutionRequest, KernelExecutionGateway
from worldcore.plugins.sandbox import PluginProcessSupervisor, SandboxUnavailableError


def _request(tmp_path, **overrides):
    (tmp_path / "main.py").write_text("# launcher-owned entrypoint\n")
    values = {
        "tenant_id": "tenant.example",
        "module_id": "plugin.sample",
        "plugin_id": "sample.plugin",
        "version": "1.0.0",
        "permission": "plugin.execute",
        "package_root": str(tmp_path),
        "entrypoint": "main.py",
        "payload": {"value": 7},
        "cpu_units": 2,
        "memory_mb": 32,
    }
    values.update(overrides)
    return ExecutionRequest(**values)


def _kernel(tmp_path):
    kernel = Kernel(tmp_path / "kernel.sqlite3")
    kernel.register_module("plugin.sample", "1.0.0")
    kernel.enable_module("plugin.sample")
    kernel.grant_tenant_capability("tenant.example", "plugin.sample", "plugin.execute")
    kernel.resources.set_tenant_limits(
        "tenant.example", cpu_units=100, memory_mb=1024
    )
    kernel.resources.set_module_limits(
        "plugin.sample", cpu_units=10, memory_mb=128
    )
    return kernel


def test_gateway_denies_execution_without_sandbox(tmp_path):
    kernel = _kernel(tmp_path)
    gateway = KernelExecutionGateway(kernel, PluginProcessSupervisor())
    with pytest.raises(SandboxUnavailableError):
        gateway.execute(_request(tmp_path))
    assert kernel.resources.usage().cpu_units == 0


def test_gateway_authorizes_and_releases_quota_after_execution(tmp_path):
    kernel = _kernel(tmp_path)
    launcher = [
        sys.executable, "-c",
        "import json,sys; req=json.load(sys.stdin); "
        "print(json.dumps({'tenant_module':req['payload']['module_id']}))",
    ]
    gateway = KernelExecutionGateway(kernel, PluginProcessSupervisor(launcher))
    result = gateway.execute(_request(tmp_path))
    assert result.output == {"tenant_module": "plugin.sample"}
    assert kernel.resources.usage("plugin.sample").cpu_units == 0


def test_gateway_rejects_missing_capability(tmp_path):
    kernel = Kernel(tmp_path / "kernel.sqlite3")
    kernel.register_module("plugin.sample", "1.0.0")
    kernel.enable_module("plugin.sample")
    kernel.resources.set_module_limits("plugin.sample", cpu_units=10, memory_mb=128)
    gateway = KernelExecutionGateway(
        kernel, PluginProcessSupervisor([sys.executable, "-c", "print('{}')"])
    )
    with pytest.raises(PermissionError, match="capability not granted for tenant"):
        gateway.execute(_request(tmp_path))


def test_gateway_rejects_non_finite_json_values(tmp_path):
    kernel = _kernel(tmp_path)
    gateway = KernelExecutionGateway(
        kernel, PluginProcessSupervisor([sys.executable, "-c", "print('{}')"])
    )
    with pytest.raises(ValueError, match="finite JSON"):
        gateway.execute(_request(tmp_path, payload={"bad": float("nan")}))


def test_gateway_releases_quota_when_sandbox_fails(tmp_path):
    kernel = _kernel(tmp_path)
    gateway = KernelExecutionGateway(
        kernel, PluginProcessSupervisor([sys.executable, "-c", "raise SystemExit(3)"])
    )
    with pytest.raises(Exception):
        gateway.execute(_request(tmp_path))
    assert kernel.resources.usage("plugin.sample").cpu_units == 0


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("tenant_id", ""),
        ("module_id", ""),
        ("plugin_id", ""),
        ("version", ""),
        ("permission", ""),
        ("entrypoint", ""),
        ("cpu_units", 0),
        ("cpu_units", True),
        ("memory_mb", -1),
    ],
)
def test_gateway_rejects_invalid_execution_contract_before_reserving(tmp_path, field, value):
    kernel = _kernel(tmp_path)
    gateway = KernelExecutionGateway(
        kernel, PluginProcessSupervisor([sys.executable, "-c", "print('{}')"])
    )
    with pytest.raises(ValueError):
        gateway.execute(_request(tmp_path, **{field: value}))
    assert kernel.resources.usage().cpu_units == 0
    assert kernel.resources.usage().memory_mb == 0


@pytest.mark.parametrize("execution_id", ["", "   ", "x" * 129, False])
def test_gateway_rejects_invalid_execution_id_before_authorization_or_quota(tmp_path, execution_id):
    kernel = Kernel(tmp_path / "kernel.sqlite3")
    gateway = KernelExecutionGateway(
        kernel, PluginProcessSupervisor([sys.executable, "-c", "print('{}')"])
    )
    request = _request(tmp_path)
    with pytest.raises(ValueError, match="execution_id"):
        gateway.execute(request, execution_id=execution_id)
    assert kernel.resources.usage().cpu_units == 0
    assert kernel.resources.usage().memory_mb == 0



def test_gateway_does_not_treat_legacy_global_grant_as_tenant_authorization(tmp_path):
    kernel = Kernel(tmp_path / "legacy-global-grant.sqlite3")
    kernel.register_module("plugin.sample", "1.0.0")
    kernel.enable_module("plugin.sample")
    kernel.grant_capability("plugin.sample", "plugin.execute")
    kernel.resources.set_module_limits("plugin.sample", cpu_units=10, memory_mb=128)
    gateway = KernelExecutionGateway(
        kernel, PluginProcessSupervisor([sys.executable, "-c", "print('{}')"])
    )
    with pytest.raises(PermissionError, match="capability not granted for tenant"):
        gateway.execute(_request(tmp_path))
    assert kernel.resources.usage("plugin.sample").cpu_units == 0


def test_tenant_capability_grants_are_isolated_and_persistent(tmp_path):
    database = tmp_path / "tenant-grants.sqlite3"
    kernel = Kernel(database)
    kernel.register_module("plugin.sample", "1.0.0")
    kernel.enable_module("plugin.sample")
    assert kernel.grant_tenant_capability(
        "tenant.alpha", "plugin.sample", "plugin.execute"
    )
    assert not kernel.grant_tenant_capability(
        "tenant.alpha", "plugin.sample", "plugin.execute"
    )
    assert kernel.require_tenant_capability(
        "tenant.alpha", "plugin.sample", "plugin.execute"
    ) is None
    with pytest.raises(PermissionError, match="capability not granted for tenant"):
        kernel.require_tenant_capability(
            "tenant.beta", "plugin.sample", "plugin.execute"
        )
    restored = Kernel(database)
    assert restored.require_tenant_capability(
        "tenant.alpha", "plugin.sample", "plugin.execute"
    ) is None
    with pytest.raises(PermissionError, match="capability not granted for tenant"):
        restored.require_tenant_capability(
            "tenant.beta", "plugin.sample", "plugin.execute"
        )


def test_revoking_tenant_grant_does_not_revoke_another_tenant(tmp_path):
    kernel = Kernel(tmp_path / "tenant-revoke.sqlite3")
    kernel.register_module("plugin.sample", "1.0.0")
    kernel.enable_module("plugin.sample")
    kernel.grant_tenant_capability("tenant.alpha", "plugin.sample", "plugin.execute")
    kernel.grant_tenant_capability("tenant.beta", "plugin.sample", "plugin.execute")
    assert kernel.revoke_tenant_capability(
        "tenant.alpha", "plugin.sample", "plugin.execute"
    )
    with pytest.raises(PermissionError, match="capability not granted for tenant"):
        kernel.require_tenant_capability(
            "tenant.alpha", "plugin.sample", "plugin.execute"
        )
    assert kernel.require_tenant_capability(
        "tenant.beta", "plugin.sample", "plugin.execute"
    ) is None



def test_tenant_grant_changes_and_audit_entries_commit_atomically(tmp_path):
    kernel = Kernel(tmp_path / "tenant-grant-audit.sqlite3")
    kernel.register_module("plugin.sample", "1.0.0")
    kernel.enable_module("plugin.sample")

    assert kernel.grant_tenant_capability(
        "tenant.alpha", "plugin.sample", "plugin.execute"
    )
    granted_audit = kernel.list_audit()
    assert granted_audit[0]["action"] == "kernel.tenant_capability.granted"
    assert granted_audit[0]["payload"]["tenant_id"] == "tenant.alpha"
    assert kernel.audit_integrity()["ok"] is True

    assert kernel.revoke_tenant_capability(
        "tenant.alpha", "plugin.sample", "plugin.execute"
    )
    revoked_audit = kernel.list_audit()
    assert revoked_audit[0]["action"] == "kernel.tenant_capability.revoked"
    assert revoked_audit[0]["payload"]["tenant_id"] == "tenant.alpha"
    assert kernel.audit_integrity()["ok"] is True


@pytest.mark.parametrize(
    "tenant_id",
    [
        "../tenant",
        "tenant/alpha",
        "tenant alpha",
        "tenant\x00alpha",
        "tenant\nalpha",
        "équipe",
        "x" * 129,
        "",
    ],
)
def test_tenant_identity_rejects_noncanonical_values(tmp_path, tenant_id):
    kernel = Kernel(tmp_path / "tenant-id-validation.sqlite3")
    with pytest.raises(ValueError, match="tenant_id"):
        kernel.grant_tenant_capability(
            tenant_id, "plugin.sample", "plugin.execute"
        )


def test_tenant_authorization_validates_module_and_capability_before_lookup(tmp_path):
    kernel = Kernel(tmp_path / "tenant-capability-validation.sqlite3")
    for module_id, capability in [
        ("../module", "plugin.execute"),
        ("plugin.sample", "../execute"),
        ("plugin.sample", "bad capability"),
    ]:
        with pytest.raises(ValueError, match="valid lowercase identifiers"):
            kernel.require_tenant_capability(
                "tenant.alpha", module_id, capability
            )



def test_gateway_records_allow_before_sandbox_execution(tmp_path):
    kernel = _kernel(tmp_path)
    audit = SecurityAuditStore(tmp_path / "security-audit.sqlite3")
    launcher = [sys.executable, "-c", "print('{}')"]
    gateway = KernelExecutionGateway(
        kernel, PluginProcessSupervisor(launcher), audit_store=audit
    )
    result = gateway.execute(
        _request(tmp_path, principal_id="user.alice"), execution_id="exec.audit.allow"
    )
    assert result.output == {}
    events = audit.list_events()
    assert len(events) == 1
    assert events[0]["outcome"] == "allow"
    assert events[0]["actor_id"] == "user.alice"
    assert audit.verify_chain()["valid"] is True


def test_gateway_denial_is_audited(tmp_path):
    kernel = Kernel(tmp_path / "kernel.sqlite3")
    kernel.register_module("plugin.sample", "1.0.0")
    kernel.enable_module("plugin.sample")
    audit = SecurityAuditStore(tmp_path / "security-audit.sqlite3")
    gateway = KernelExecutionGateway(
        kernel,
        PluginProcessSupervisor([sys.executable, "-c", "print('{}')"]),
        audit_store=audit,
    )
    with pytest.raises(PermissionError):
        gateway.execute(_request(tmp_path, principal_id="user.alice"))
    event = audit.list_events()[0]
    assert event["outcome"] == "deny"
    assert event["reason_code"] == "tenant_capability_denied"


def test_gateway_fails_closed_when_allow_audit_is_unavailable(tmp_path, monkeypatch):
    kernel = _kernel(tmp_path)
    audit = SecurityAuditStore(tmp_path / "security-audit.sqlite3")

    def fail_record(**kwargs):
        raise OSError("disk unavailable")

    monkeypatch.setattr(audit, "record", fail_record)
    gateway = KernelExecutionGateway(
        kernel,
        PluginProcessSupervisor([sys.executable, "-c", "print('{}')"]),
        audit_store=audit,
    )
    with pytest.raises(PermissionError, match="security audit is unavailable"):
        gateway.execute(_request(tmp_path, principal_id="user.alice"))
    assert kernel.resources.usage("plugin.sample").cpu_units == 0


def test_gateway_enforces_central_policy_when_rules_are_activated(tmp_path):
    kernel = _kernel(tmp_path)
    database = tmp_path / "policy.sqlite3"
    permissions = ModulePermissionService(ModulePermissionStore(database))
    policies = PolicyStore(database)
    policies.add_rule(
        name="allow tenant plugin execution", effect="allow", created_by="admin.root",
        principal_id="user.alice", action="plugin.execute",
        resource_type="plugin", resource_id="sample.plugin",
        module_id="plugin.sample", tenant_id="tenant.example",
    )
    permissions.grant(
        module_id="plugin.sample", principal_id="user.alice",
        capability="plugin.execute", actor_id="admin.root",
        tenant_id="tenant.example",
    )
    policy_service = CentralPolicyDecisionService(policies, permissions)
    audit = SecurityAuditStore(tmp_path / "security-audit.sqlite3")
    gateway = KernelExecutionGateway(
        kernel,
        PluginProcessSupervisor([sys.executable, "-c", "print('{}')"]),
        audit_store=audit,
        policy_service=policy_service,
    )
    result = gateway.execute(
        _request(tmp_path, principal_id="user.alice"), execution_id="exec.policy.allow"
    )
    assert result.output == {}
    assert policies.decisions("user.alice")[0]["effect"] == "allow"
    assert audit.list_events()[0]["outcome"] == "allow"


def test_gateway_denies_unmatched_central_policy_when_rules_are_active(tmp_path):
    kernel = _kernel(tmp_path)
    database = tmp_path / "policy.sqlite3"
    permissions = ModulePermissionService(ModulePermissionStore(database))
    policies = PolicyStore(database)
    policies.add_rule(
        name="allow another action", effect="allow", created_by="admin.root",
        action="plugin.install", module_id="plugin.sample",
        tenant_id="tenant.example",
    )
    policy_service = CentralPolicyDecisionService(policies, permissions)
    audit = SecurityAuditStore(tmp_path / "security-audit.sqlite3")
    gateway = KernelExecutionGateway(
        kernel,
        PluginProcessSupervisor([sys.executable, "-c", "print('{}')"]),
        audit_store=audit,
        policy_service=policy_service,
    )
    with pytest.raises(PermissionError, match="central policy"):
        gateway.execute(_request(tmp_path, principal_id="user.alice"))
    assert kernel.resources.usage("plugin.sample").cpu_units == 0
    assert audit.list_events()[0]["outcome"] == "deny"
