from __future__ import annotations

import pytest

from worldcore.ai.orchestrator import AIOrchestrator, SubfunctionNotReady
from worldcore.ai.subfunction_registry import SubfunctionDefinition, SubfunctionRegistry


def make_orchestrator(tmp_path):
    registry = SubfunctionRegistry(tmp_path / "subfunctions.db")
    registry.register_catalogue([
        SubfunctionDefinition(
            subfunction_id="ORC-0003",
            area_id="ORC-01",
            name="Příjem požadavku: validace",
        )
    ])
    orchestrator = AIOrchestrator()
    orchestrator.attach_subfunction_registry(registry)
    return orchestrator, registry


def verify(registry):
    registry.set_status(
        "ORC-0003", "implemented", actor_id="test",
        implementation_ref="worldcore/ai/handler_registry.py",
    )
    registry.set_status(
        "ORC-0003", "verified", actor_id="test",
        implementation_ref="worldcore/ai/handler_registry.py",
        test_ref="tests/test_ai_subfunction_handlers.py",
    )


def test_handler_cannot_run_before_subfunction_is_verified(tmp_path):
    orchestrator, _registry = make_orchestrator(tmp_path)
    with pytest.raises(SubfunctionNotReady):
        orchestrator.execute_subfunction("ORC-0003", {"prompt": "hello"})


def test_verified_handler_executes_and_returns_json_data(tmp_path):
    orchestrator, registry = make_orchestrator(tmp_path)
    verify(registry)
    assert orchestrator.execute_subfunction(
        "ORC-0003", {"prompt": "hello", "provider": "ollama", "model": "small"}
    )["valid"] is True
    assert orchestrator.available_subfunction_handlers() == ("ORC-0003",)


def test_handler_must_be_explicitly_registered(tmp_path):
    orchestrator, registry = make_orchestrator(tmp_path)
    verify(registry)

    registry.register_catalogue([
        SubfunctionDefinition("ORC-0004", "ORC-01", "No handler")
    ])
    registry.set_status(
        "ORC-0004", "implemented", actor_id="test", implementation_ref="unit-test"
    )
    registry.set_status(
        "ORC-0004", "verified", actor_id="test",
        implementation_ref="unit-test", test_ref="unit-test",
    )
    with pytest.raises(KeyError, match="No trusted handler"):
        orchestrator.execute_subfunction("ORC-0004", {})


def test_duplicate_handler_registration_is_rejected(tmp_path):
    orchestrator, _registry = make_orchestrator(tmp_path)
    handler = lambda data: {"ok": True}
    orchestrator.register_subfunction_handler("ORC-9999", handler)

    with pytest.raises(ValueError, match="already registered"):
        orchestrator.register_subfunction_handler("ORC-9999", handler)


def test_non_json_handler_output_is_rejected(tmp_path):
    orchestrator, registry = make_orchestrator(tmp_path)
    verify(registry)
    registry.register_catalogue([
        SubfunctionDefinition("ORC-0004", "ORC-01", "Bad result")
    ])
    registry.set_status(
        "ORC-0004", "implemented", actor_id="test", implementation_ref="unit-test"
    )
    registry.set_status(
        "ORC-0004", "verified", actor_id="test",
        implementation_ref="unit-test", test_ref="unit-test",
    )
    orchestrator.register_subfunction_handler(
        "ORC-0004", lambda data: {"not_serializable": object()}
    )

    with pytest.raises(TypeError, match="JSON-safe"):
        orchestrator.execute_subfunction("ORC-0004", {})


def test_builtin_intake_validator_normalizes_explicit_request(tmp_path):
    orchestrator, registry = make_orchestrator(tmp_path)
    verify(registry)

    result = orchestrator.execute_subfunction(
        "ORC-0003",
        {"prompt": "  Build a plan  ", "provider": " ollama ", "model": " small "},
    )
    assert result == {
        "prompt": "Build a plan",
        "provider": "ollama",
        "model": "small",
        "valid": True,
    }


@pytest.mark.parametrize(
    "payload",
    [
        {"prompt": " ", "provider": "ollama", "model": "small"},
        {"prompt": "hello", "provider": "", "model": "small"},
        {"prompt": "hello", "provider": "ollama", "model": ""},
        {"prompt": "hello", "provider": "ollama"},
    ],
)
def test_builtin_intake_validator_rejects_incomplete_request(tmp_path, payload):
    orchestrator, registry = make_orchestrator(tmp_path)
    verify(registry)

    with pytest.raises(ValueError):
        orchestrator.execute_subfunction("ORC-0003", payload)
