"""Explicit-provider AI orchestration with bounded asynchronous scheduling."""

from __future__ import annotations

import math
from concurrent.futures import Future
from dataclasses import dataclass
from threading import RLock

from worldcore.ai.providers import AIProvider, ProviderUnavailable
from worldcore.compute import VirtualComputeFabric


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
    """Routes only to named providers and bounds concurrent local requests.

    The default is one active generation and four queued requests. The 1,024
    virtual fabric lanes are not used as a concurrency setting. Applications
    must close the orchestrator when its lifecycle ends.
    """

    def __init__(self, *, max_workers: int = 1, max_queued: int = 4) -> None:
        self._providers: dict[str, AIProvider] = {}
        self._lock = RLock()
        self._fabric = VirtualComputeFabric(
            max_workers=max_workers,
            max_queued=max_queued,
            thread_name_prefix="worldcore-ai",
        )

    def register_provider(self, provider: AIProvider) -> None:
        name = getattr(provider, "name", None)
        if not isinstance(name, str) or not name.strip():
            raise ValueError("Provider must expose a non-empty name")
        with self._lock:
            if name in self._providers:
                raise ValueError(f"Provider already registered: {name!r}")
            self._providers[name] = provider

    def available_providers(self) -> tuple[str, ...]:
        with self._lock:
            return tuple(sorted(self._providers))

    def _resolve(self, request: GenerationRequest) -> AIProvider:
        if not isinstance(request, GenerationRequest):
            raise TypeError("request must be a GenerationRequest")
        if not isinstance(request.prompt, str) or not request.prompt.strip():
            raise ValueError("Prompt must not be empty")
        if not isinstance(request.provider, str) or not request.provider.strip():
            raise NoProviderConfigured(
                "Select a provider explicitly; no default provider is configured"
            )
        if not isinstance(request.model, str) or not request.model.strip():
            raise ValueError("Model must not be empty")
        if (
            isinstance(request.timeout, bool)
            or not isinstance(request.timeout, (int, float))
            or not math.isfinite(request.timeout)
            or request.timeout <= 0
        ):
            raise ValueError("Timeout must be a finite positive number")
        with self._lock:
            provider = self._providers.get(request.provider)
        if provider is None:
            raise NoProviderConfigured(
                f"Provider {request.provider!r} is not registered"
            )
        return provider

    def generate(self, request: GenerationRequest) -> GenerationResult:
        provider = self._resolve(request)
        response = provider.generate(
            request.prompt,
            model=request.model,
            timeout=float(request.timeout),
        )
        if response.provider != request.provider:
            raise ProviderUnavailable("Provider identity mismatch in generation response")
        if not isinstance(response.text, str):
            raise ProviderUnavailable("Provider returned non-text content")
        return GenerationResult(
            text=response.text,
            provider=response.provider,
            model=response.model,
        )

    def submit(self, request: GenerationRequest) -> Future[GenerationResult]:
        """Queue a generation request; raises FabricFull when bounded capacity is full."""
        self._resolve(request)
        return self._fabric.submit(self.generate, request)

    def capacity_snapshot(self) -> dict[str, int | bool]:
        """Expose bounded runtime capacity without task prompts or content."""
        return self._fabric.snapshot()

    def shutdown(self, *, wait: bool = True, cancel_pending: bool = False) -> None:
        """Stop accepting requests and optionally cancel requests not yet started."""
        self._fabric.shutdown(wait=wait, cancel_futures=cancel_pending)
