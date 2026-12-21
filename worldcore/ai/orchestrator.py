"""Bounded, explicit-provider AI orchestration for WORLD CORE X."""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from threading import BoundedSemaphore, RLock
from time import monotonic

from worldcore.ai.providers import AIProvider, ProviderResponse, ProviderUnavailable


class NoProviderConfigured(RuntimeError):
    """No provider was explicitly selected or registered for this request."""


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
    """Routes bounded generation requests to exactly one explicitly selected provider.

    The orchestrator owns provider registration, request validation, concurrency
    admission and response-contract validation. It does not silently fall back,
    execute tools, or perform business side effects.
    """

    MAX_PROMPT_BYTES = 512 * 1024
    MAX_RESULT_BYTES = 1024 * 1024
    MIN_TIMEOUT_SECONDS = 0.1
    MAX_TIMEOUT_SECONDS = 600.0

    def __init__(self, *, max_concurrent_generations: int = 4) -> None:
        if (
            isinstance(max_concurrent_generations, bool)
            or not isinstance(max_concurrent_generations, int)
            or not 1 <= max_concurrent_generations <= 32
        ):
            raise ValueError("max_concurrent_generations must be an integer from 1 to 32")
        self._providers: dict[str, AIProvider] = {}
        self._lock = RLock()
        self._capacity = BoundedSemaphore(max_concurrent_generations)

    @staticmethod
    def _validate_identifier(value: object, *, field: str, maximum: int) -> str:
        if (
            not isinstance(value, str)
            or not value
            or value != value.strip()
            or len(value) > maximum
            or any(ord(char) < 32 for char in value)
        ):
            raise ValueError(
                f"{field} must be a canonical non-empty string of at most {maximum} characters"
            )
        return value

    @classmethod
    def _validate_request(cls, request: GenerationRequest) -> None:
        if not isinstance(request, GenerationRequest):
            raise TypeError("request must be a GenerationRequest")
        if not isinstance(request.prompt, str) or not request.prompt.strip():
            raise ValueError("Prompt must not be empty")
        try:
            prompt_size = len(request.prompt.encode("utf-8"))
        except UnicodeEncodeError as exc:
            raise ValueError("Prompt must contain valid UTF-8 text") from exc
        if prompt_size > cls.MAX_PROMPT_BYTES:
            raise ValueError("Prompt exceeds the configured byte limit")
        cls._validate_identifier(request.provider, field="provider", maximum=100)
        cls._validate_identifier(request.model, field="model", maximum=200)
        if (
            isinstance(request.timeout, bool)
            or not isinstance(request.timeout, (int, float))
            or not isfinite(request.timeout)
            or not cls.MIN_TIMEOUT_SECONDS <= request.timeout <= cls.MAX_TIMEOUT_SECONDS
        ):
            raise ValueError(
                "timeout must be between "
                f"{cls.MIN_TIMEOUT_SECONDS} and {cls.MAX_TIMEOUT_SECONDS} seconds"
            )

    def register_provider(self, provider: AIProvider) -> None:
        name = self._validate_identifier(
            getattr(provider, "name", None), field="provider.name", maximum=100
        )
        if not callable(getattr(provider, "generate", None)):
            raise ValueError("Provider must implement a callable generate method")
        with self._lock:
            if name in self._providers:
                raise ValueError(f"Provider is already registered: {name!r}")
            self._providers[name] = provider

    def available_providers(self) -> tuple[str, ...]:
        with self._lock:
            return tuple(sorted(self._providers))

    def generate(self, request: GenerationRequest) -> GenerationResult:
        self._validate_request(request)
        with self._lock:
            provider = self._providers.get(request.provider)
        if provider is None:
            raise NoProviderConfigured(
                f"Provider {request.provider!r} is not registered; no fallback is configured"
            )

        started = monotonic()
        if not self._capacity.acquire(timeout=float(request.timeout)):
            raise ProviderUnavailable(
                "AI generation capacity was not available before the deadline"
            )
        try:
            remaining = float(request.timeout) - (monotonic() - started)
            if remaining <= 0:
                raise ProviderUnavailable(
                    "AI generation deadline expired before provider invocation"
                )
            response = provider.generate(
                request.prompt,
                model=request.model,
                timeout=remaining,
            )
        finally:
            self._capacity.release()

        if not isinstance(response, ProviderResponse):
            raise ProviderUnavailable("Provider returned an invalid response contract")
        if response.provider != request.provider:
            raise ProviderUnavailable("Provider identity mismatch in generation response")
        if response.model != request.model:
            raise ProviderUnavailable("Model identity mismatch in generation response")
        if not isinstance(response.text, str) or not response.text.strip():
            raise ProviderUnavailable("Provider returned an empty or invalid text response")
        try:
            result_size = len(response.text.encode("utf-8"))
        except UnicodeEncodeError as exc:
            raise ProviderUnavailable("Provider returned invalid UTF-8 text") from exc
        if result_size > self.MAX_RESULT_BYTES:
            raise ProviderUnavailable("Provider response exceeds the configured byte limit")

        return GenerationResult(
            text=response.text,
            provider=response.provider,
            model=response.model,
        )
