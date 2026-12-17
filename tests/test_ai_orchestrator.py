from dataclasses import dataclass

import pytest

from worldcore.ai.orchestrator import (
    AIOrchestrator,
    GenerationRequest,
    NoProviderConfigured,
)
from worldcore.ai.providers import ProviderResponse


@dataclass
class FakeProvider:
    name: str = "local-test"

    def generate(self, prompt: str, *, model: str, timeout: float = 60.0) -> ProviderResponse:
        return ProviderResponse(text=f"{model}:{prompt}", provider=self.name, model=model)


def test_provider_must_be_selected_and_registered() -> None:
    orchestrator = AIOrchestrator()
    with pytest.raises(NoProviderConfigured):
        orchestrator.generate(GenerationRequest("hello", "ollama", "tiny"))
    orchestrator.register_provider(FakeProvider())
    with pytest.raises(NoProviderConfigured):
        orchestrator.generate(GenerationRequest("hello", "cloud", "model"))


def test_generate_routes_only_to_named_provider() -> None:
    orchestrator = AIOrchestrator()
    orchestrator.register_provider(FakeProvider())
    result = orchestrator.generate(GenerationRequest("hello", "local-test", "tiny"))
    assert result.text == "tiny:hello"
    assert result.provider == "local-test"
    assert orchestrator.available_providers() == ("local-test",)


def test_invalid_requests_are_rejected() -> None:
    orchestrator = AIOrchestrator()
    orchestrator.register_provider(FakeProvider())
    with pytest.raises(ValueError):
        orchestrator.generate(GenerationRequest("  ", "local-test", "tiny"))
    with pytest.raises(ValueError):
        orchestrator.generate(GenerationRequest("hello", "local-test", "tiny", timeout=0))


def test_duplicate_provider_is_rejected() -> None:
    orchestrator = AIOrchestrator()
    orchestrator.register_provider(FakeProvider())
    with pytest.raises(ValueError):
        orchestrator.register_provider(FakeProvider())
