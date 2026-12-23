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
