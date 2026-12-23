"""Kernel execution contract size and encoding boundary tests."""
import pytest

from worldcore.kernel.execution import ExecutionRequest, KernelExecutionGateway


def _request(payload):
    return ExecutionRequest(
        tenant_id="tenant.example",
        module_id="plugin.sample",
        plugin_id="sample.plugin",
        version="1.0.0",
        permission="plugin.execute",
        package_root="/unused",
        entrypoint="main.py",
        payload=payload,
    )


@pytest.mark.parametrize("value", [True, 0, -1, 1.5, "1024"])
def test_gateway_requires_positive_integer_payload_limit(value):
    with pytest.raises(ValueError, match="max_payload_bytes"):
        KernelExecutionGateway(object(), object(), max_payload_bytes=value)


def test_gateway_rejects_payload_over_byte_limit_before_kernel_access():
    gateway = KernelExecutionGateway(object(), object(), max_payload_bytes=6)
    with pytest.raises(ValueError, match="byte limit"):
        gateway.execute(_request({"a": 1}))


def test_gateway_counts_utf8_bytes_not_python_characters():
    gateway = KernelExecutionGateway(object(), object(), max_payload_bytes=6)
    with pytest.raises(ValueError, match="byte limit"):
        gateway.execute(_request({"x": "€"}))


def test_gateway_rejects_unpaired_surrogates_before_kernel_access():
    gateway = KernelExecutionGateway(object(), object())
    with pytest.raises(ValueError, match="UTF-8 JSON"):
        gateway.execute(_request({"x": "\ud800"}))


def test_gateway_rejects_excessively_nested_payload_before_kernel_access():
    payload = []
    cursor = payload
    for _ in range(1_200):
        child = []
        cursor.append(child)
        cursor = child
    gateway = KernelExecutionGateway(object(), object())
    with pytest.raises(ValueError, match="UTF-8 JSON"):
        gateway.execute(_request({"nested": payload}))


def test_gateway_rejects_missing_package_before_kernel_access(tmp_path):
    request = _request({})
    request = ExecutionRequest(
        **{**request.__dict__, "package_root": str(tmp_path / "missing")}
    )
    gateway = KernelExecutionGateway(object(), object())
    with pytest.raises(ValueError, match="unavailable"):
        gateway.execute(request)


def test_gateway_rejects_entrypoint_symlink_escape_before_kernel_access(tmp_path):
    package = tmp_path / "package"
    package.mkdir()
    outside = tmp_path / "outside.py"
    outside.write_text("pass", encoding="utf-8")
    (package / "main.py").symlink_to(outside)
    request = ExecutionRequest(
        tenant_id="tenant.example",
        module_id="plugin.sample",
        plugin_id="sample.plugin",
        version="1.0.0",
        permission="plugin.execute",
        package_root=str(package),
        entrypoint="main.py",
        payload={},
    )
    gateway = KernelExecutionGateway(object(), object())
    with pytest.raises(ValueError, match="inside package_root"):
        gateway.execute(request)
