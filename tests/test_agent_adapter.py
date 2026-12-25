"""Tests for explicit provider-backed OMEGA agent handlers."""
import asyncio

import pytest

from worldcore.agent_adapter import register_ai_agent_handlers
from worldcore.agents import AgentFleet
from worldcore.ai.orchestrator import GenerationResult, GenerationRequest
from worldcore.app import create_app


class FakeOrchestrator:
    def available_providers(self):
        return ("local-test",)

    def generate(self, request: GenerationRequest):
        assert request.provider == "local-test"
        assert "Role instructions:" in request.prompt
        assert "untrusted evidence" in request.prompt
        return GenerationResult("findings with evidence", request.provider, request.model)


def test_provider_adapter_registers_all_specialist_roles_and_returns_provenance():
    async def scenario():
        fleet = AgentFleet()
        count = register_ai_agent_handlers(
            fleet, FakeOrchestrator(), provider="local-test", model="test-model"
        )
        assert count == 40
        assert fleet.status()["configured_handler_count"] == 40
        await fleet.submit("adapter-1", "agent-40", "Review the preceding work")
        result = await fleet.run_one()
        assert result.state.value == "succeeded"
        assert result.result == {
            "agent_id": "agent-40",
            "provider": "local-test",
            "model": "test-model",
            "text": "findings with evidence",
        }

    asyncio.run(scenario())


def test_provider_adapter_requires_explicit_registered_provider():
    fleet = AgentFleet()
    with pytest.raises(ValueError, match="explicitly configured"):
        register_ai_agent_handlers(fleet, FakeOrchestrator(), provider="", model="")
    with pytest.raises(ValueError, match="not registered"):
        register_ai_agent_handlers(
            fleet, FakeOrchestrator(), provider="missing", model="test-model"
        )


def test_application_registers_agent_handlers_only_with_explicit_provider_and_model(tmp_path, monkeypatch):
    monkeypatch.delenv("WORLDCORE_API_TOKEN", raising=False)
    monkeypatch.delenv("WORLDCORE_READ_TOKEN", raising=False)
    monkeypatch.setenv("WORLDCORE_AGENT_PROVIDER", "ollama")
    monkeypatch.setenv("WORLDCORE_AGENT_MODEL", "explicit-test-model")
    application = create_app(tmp_path / "agent-runtime-config.sqlite3")
    assert application.state.omega.agent_fleet.status()["configured_handler_count"] == 40

    monkeypatch.delenv("WORLDCORE_AGENT_PROVIDER", raising=False)
    monkeypatch.delenv("WORLDCORE_AGENT_MODEL", raising=False)
    unconfigured = create_app(tmp_path / "agent-runtime-unconfigured.sqlite3")
    assert unconfigured.state.omega.agent_fleet.status()["configured_handler_count"] == 0
