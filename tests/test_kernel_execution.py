"""Fail-closed kernel execution gateway tests."""
import sys

import pytest

from worldcore.kernel import Kernel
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


def _kernel(tmp_path, tenant_id="tenant.example"):
    kernel = Kernel(tmp_path / "kernel.sqlite3")
    kernel.register_module("plugin.sample", "1.0.0")
    kernel.enable_module("plugin.sample")
    kernel.grant_capability("plugin.sample", "plugin.execute")
    kernel.resources.set_module_limits(
        "plugin.sample", tenant_id=tenant_id, cpu_units=10, memory_mb=128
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
    assert kernel.resources.usage("plugin.sample", tenant_id="tenant.example").cpu_units == 0


def test_gateway_rejects_missing_capability(tmp_path):
    kernel = Kernel(tmp_path / "kernel.sqlite3")
    kernel.register_module("plugin.sample", "1.0.0")
    kernel.enable_module("plugin.sample")
    kernel.resources.set_module_limits(
        "plugin.sample", tenant_id="tenant.example", cpu_units=10, memory_mb=128
    )
    gateway = KernelExecutionGateway(
        kernel, PluginProcessSupervisor([sys.executable, "-c", "print('{}')"])
    )
    with pytest.raises(PermissionError, match="capability not granted"):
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
    assert kernel.resources.usage("plugin.sample", tenant_id="tenant.example").cpu_units == 0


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


def test_tenant_quotas_are_independent_for_the_same_module(tmp_path):
    kernel = _kernel(tmp_path)
    kernel.resources.set_module_limits(
        "plugin.sample", tenant_id="tenant.other", cpu_units=2, memory_mb=32
    )
    first = kernel.resources.reserve(
        "plugin.sample", tenant_id="tenant.example", cpu_units=2, memory_mb=32
    )
    second = kernel.resources.reserve(
        "plugin.sample", tenant_id="tenant.other", cpu_units=2, memory_mb=32
    )
    assert kernel.resources.usage("plugin.sample", tenant_id="tenant.example").cpu_units == 2
    assert kernel.resources.usage("plugin.sample", tenant_id="tenant.other").cpu_units == 2
    assert kernel.resources.usage("plugin.sample").cpu_units == 4
    kernel.resources.release(first.reservation_id)
    kernel.resources.release(second.reservation_id)


def test_tenant_without_explicit_quota_is_denied_even_if_another_tenant_has_one(tmp_path):
    kernel = _kernel(tmp_path)
    with pytest.raises(PermissionError, match="tenant/module"):
        kernel.resources.reserve(
            "plugin.sample", tenant_id="tenant.other", cpu_units=1, memory_mb=1
        )



def test_gateway_rechecks_tenant_permission_immediately_before_launch_and_releases_quota(tmp_path):
    kernel = _kernel(tmp_path)
    supervisor = PluginProcessSupervisor(
        [sys.executable, "-c", "print('{}')"],
    )

    class RuntimePolicy:
        def __init__(self):
            self.calls = []

        def prepare_execution(self, **kwargs):
            self.calls.append(kwargs)
            # Final authorization runs after quota admission; the gateway
            # must release the reservation when this check denies execution.
            usage = kernel.resources.usage("plugin.sample", tenant_id="tenant.example")
            assert usage.cpu_units == 2
            assert usage.memory_mb == 32
            raise PermissionError("permission has not been granted by this organization")

    policy = RuntimePolicy()
    gateway = KernelExecutionGateway(kernel, supervisor, runtime_policy=policy)
    request = _request(tmp_path, tenant_permission="crm.read")

    with pytest.raises(PermissionError, match="has not been granted"):
        gateway.execute(request)

    assert policy.calls == [{
        "tenant_id": "tenant.example",
        "plugin_id": "sample.plugin",
        "version": "1.0.0",
        "permission": "crm.read",
        "package_root": str(tmp_path),
        "entrypoint": "main.py",
    }]
    usage = kernel.resources.usage("plugin.sample", tenant_id="tenant.example")
    assert usage.cpu_units == 0
    assert usage.memory_mb == 0


def test_gateway_rejects_oversized_wire_request_before_reserving_quota(tmp_path):
    kernel = _kernel(tmp_path)
    supervisor = PluginProcessSupervisor(
        [sys.executable, "-c", "print('{}')"],
        max_input_bytes=256,
    )
    gateway = KernelExecutionGateway(kernel, supervisor)
    request = _request(tmp_path, payload={"value": "x" * 1024})

    with pytest.raises(ValueError, match="configured sandbox input limit"):
        gateway.execute(request)

    usage = kernel.resources.usage("plugin.sample", tenant_id="tenant.example")
    assert usage.cpu_units == 0
    assert usage.memory_mb == 0
