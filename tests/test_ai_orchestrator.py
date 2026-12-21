from dataclasses import dataclass

import pytest

from worldcore.ai.orchestrator import (
    AIOrchestrator,
    GenerationRequest,
    NoProviderConfigured,
)
from worldcore.ai.providers import ProviderResponse, ProviderUnavailable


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
    for request in (
        GenerationRequest("  ", "local-test", "tiny"),
        GenerationRequest("hello", "local-test", "tiny", timeout=0),
        GenerationRequest("hello", "local-test", "tiny", timeout=float("inf")),
        GenerationRequest("hello", "local-test", "tiny", timeout=float("nan")),
        GenerationRequest("hello", " local-test", "tiny"),
        GenerationRequest("hello", "local-test", "tiny\n"),
    ):
        with pytest.raises(ValueError):
            orchestrator.generate(request)


def test_prompt_size_is_bounded() -> None:
    orchestrator = AIOrchestrator()
    orchestrator.register_provider(FakeProvider())
    prompt = "x" * (AIOrchestrator.MAX_PROMPT_BYTES + 1)
    with pytest.raises(ValueError, match="byte limit"):
        orchestrator.generate(GenerationRequest(prompt, "local-test", "tiny"))


def test_duplicate_provider_is_rejected() -> None:
    orchestrator = AIOrchestrator()
    orchestrator.register_provider(FakeProvider())
    with pytest.raises(ValueError, match="already registered"):
        orchestrator.register_provider(FakeProvider())


def test_provider_response_must_match_requested_model() -> None:
    class MismatchedProvider:
        name = "mismatch"

        def generate(self, prompt: str, *, model: str, timeout: float = 60.0) -> ProviderResponse:
            return ProviderResponse("wrong model", self.name, "other-model")

    orchestrator = AIOrchestrator()
    orchestrator.register_provider(MismatchedProvider())
    with pytest.raises(ProviderUnavailable, match="Model identity mismatch"):
        orchestrator.generate(GenerationRequest("hello", "mismatch", "expected"))


def test_provider_response_must_be_nonempty_and_bounded() -> None:
    class EmptyProvider:
        name = "empty"

        def generate(self, prompt: str, *, model: str, timeout: float = 60.0) -> ProviderResponse:
            return ProviderResponse("  ", self.name, model)

    orchestrator = AIOrchestrator()
    orchestrator.register_provider(EmptyProvider())
    with pytest.raises(ProviderUnavailable, match="empty"):
        orchestrator.generate(GenerationRequest("hello", "empty", "tiny"))


def test_provider_registration_requires_generate_contract() -> None:
    class InvalidProvider:
        name = "invalid"

    with pytest.raises(ValueError, match="generate"):
        AIOrchestrator().register_provider(InvalidProvider())


def test_concurrency_limit_configuration_is_bounded() -> None:
    with pytest.raises(ValueError):
        AIOrchestrator(max_concurrent_generations=0)
    with pytest.raises(ValueError):
        AIOrchestrator(max_concurrent_generations=33)

def test_provider_response_size_is_bounded() -> None:
    class OversizedProvider:
        name = "oversized"

        def generate(self, prompt: str, *, model: str, timeout: float = 60.0) -> ProviderResponse:
            return ProviderResponse(
                "x" * (AIOrchestrator.MAX_RESULT_BYTES + 1), self.name, model
            )

    orchestrator = AIOrchestrator()
    orchestrator.register_provider(OversizedProvider())
    with pytest.raises(ProviderUnavailable, match="byte limit"):
        orchestrator.generate(GenerationRequest("hello", "oversized", "tiny"))
