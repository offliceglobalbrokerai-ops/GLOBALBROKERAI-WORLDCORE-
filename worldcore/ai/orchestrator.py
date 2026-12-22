"""Explicit-provider AI orchestration with no paid or implicit fallback."""

from __future__ import annotations

from dataclasses import dataclass

from worldcore.ai.providers import AIProvider, ProviderUnavailable


class NoProviderConfigured(RuntimeError):
    """No provider was explicitly selected for this request."""


@dataclass(frozen=True)
class GenerationRequest:
    prompt: str
    provider: str
    model: str
    timeout: float = 60.0


@dataclass(frozen=True)
class GenerationResult:
    text: str
    provider: str
    model: str


class AIOrchestrator:
    """Routes a request only to its named provider; never silently falls back."""

    def __init__(self) -> None:
        self._providers: dict[str, AIProvider] = {}

    def register_provider(self, provider: AIProvider) -> None:
        if not provider.name or provider.name in self._providers:
            raise ValueError(f"Provider already registered or has an empty name: {provider.name!r}")
        self._providers[provider.name] = provider

    def available_providers(self) -> tuple[str, ...]:
        return tuple(sorted(self._providers))

    def generate(self, request: GenerationRequest) -> GenerationResult:
        if not request.prompt.strip():
            raise ValueError("Prompt must not be empty")
        if not request.provider:
            raise NoProviderConfigured("Select a provider explicitly; no default provider is configured")
        if request.timeout <= 0:
            raise ValueError("Timeout must be greater than zero")
        provider = self._providers.get(request.provider)
        if provider is None:
            raise NoProviderConfigured(f"Provider {request.provider!r} is not registered")
        response = provider.generate(
            request.prompt,
            model=request.model,
            timeout=request.timeout,
        )
        if response.provider != request.provider:
            raise ProviderUnavailable("Provider identity mismatch in generation response")
        return GenerationResult(
            text=response.text,
            provider=response.provider,
            model=response.model,
        )
