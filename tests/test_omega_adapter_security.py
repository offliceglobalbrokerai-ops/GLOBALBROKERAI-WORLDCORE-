"""Security boundary tests for OMEGA's explicitly allowlisted service adapters."""

from types import SimpleNamespace

import pytest

from worldcore.omega_adapters import ADAPTER_SPECS, OmegaAdapterRegistry


def _registry(services=None):
    omega = SimpleNamespace(_services=services or {})
    return OmegaAdapterRegistry(omega)


def test_adapter_catalogue_has_unique_bounded_sequences_and_targets():
    sequences = [item.sequence for item in ADAPTER_SPECS]
    assert len(ADAPTER_SPECS) == 61
    assert len(sequences) == len(set(sequences))
    assert all(1 <= sequence <= 100 for sequence in sequences)
    assert all(item.service_key and item.method_name for item in ADAPTER_SPECS)


def test_unbound_adapter_fails_closed_without_execution():
    result = _registry().execute(15, {"module_id": "example", "version": "1.0"})
    assert result["status"] == "adapter_unavailable"
    assert result["executed"] is False
    assert result["adapter_id"] == "function_registry_write_adapter"


def test_adapter_invokes_only_its_declared_service_method():
    calls = []

    def register_function(**kwargs):
        calls.append(kwargs)
        return {"registered": True}

    registry = _registry({
        "function_registry": SimpleNamespace(register_function=register_function)
    })
    result = registry.execute(15, {"module_id": "example", "version": "1.0"})

    assert calls == [{"module_id": "example", "version": "1.0"}]
    assert result["status"] == "completed"
    assert result["executed"] is True
    assert result["result"] == {"registered": True}


@pytest.mark.parametrize(
    "sequence",
    [True, False, "15", 0, 101],
)
def test_adapter_rejects_invalid_sequence(sequence):
    with pytest.raises((TypeError, KeyError)):
        _registry().execute(sequence, {})


@pytest.mark.parametrize(
    "payload,error",
    [
        (None, TypeError),
        ([], TypeError),
        ({str(index): index for index in range(65)}, ValueError),
        ({1: "invalid-key"}, ValueError),
        ({"": "empty-key"}, ValueError),
        ({"x" * 129: "long-key"}, ValueError),
    ],
)
def test_adapter_rejects_malformed_or_oversized_payloads(payload, error):
    with pytest.raises(error):
        _registry().execute(15, payload)
