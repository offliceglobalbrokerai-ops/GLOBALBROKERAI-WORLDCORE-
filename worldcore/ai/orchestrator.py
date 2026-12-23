"""Explicit-provider AI orchestration with bounded asynchronous scheduling.

Provider calls run in a bounded local thread pool because the current provider
contract is synchronous. No provider is selected implicitly and no fallback,
retry, remote service, or paid dependency is introduced.
"""

from __future__ import annotations

import math
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from threading import BoundedSemaphore, RLock
from typing import Any

from worldcore.ai.providers import AIProvider, ProviderResponse, ProviderUnavailable


class NoProviderConfigured(RuntimeError):
    """No provider was explicitly selected for this request."""


class OrchestratorClosed(RuntimeError):
    """Raised when work is submitted after shutdown has started."""


class OrchestratorFull(RuntimeError):
    """Raised when active plus queued work reaches the configured bound."""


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
    """Routes to named providers and bounds concurrent local requests.

    Capacity is max_workers active calls plus max_queued waiting calls.
    Submission is non-blocking and rejects overload. Applications own this
    object's lifecycle and must call shutdown() when it is no longer needed.
    """

    def __init__(self, *, max_workers: int = 1, max_queued: int = 4) -> None:
        if isinstance(max_workers, bool) or not isinstance(max_workers, int) or max_workers < 1:
            raise ValueError("max_workers must be a positive integer")
        if isinstance(max_queued, bool) or not isinstance(max_queued, int) or max_queued < 0:
            raise ValueError("max_queued must be a non-negative integer")
        self._providers: dict[str, AIProvider] = {}
        self._lock = RLock()
        self._capacity = BoundedSemaphore(max_workers + max_queued)
        self._executor = ThreadPoolExecutor(
            max_workers=max_workers,
            thread_name_prefix="worldcore-ai",
        )
        self._max_workers = max_workers
        self._max_queued = max_queued
        self._closed = False
        self._submitted = 0
        self._completed = 0
        self._failed = 0

    def register_provider(self, provider: AIProvider) -> None:
        name = getattr(provider, "name", None)
        if not isinstance(name, str) or not name.strip():
            raise ValueError("Provider must expose a non-empty name")
        with self._lock:
            if self._closed:
                raise OrchestratorClosed("Orchestrator is shut down")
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
            if self._closed:
                raise OrchestratorClosed("Orchestrator is shut down")
            provider = self._providers.get(request.provider)
        if provider is None:
            raise NoProviderConfigured(
                f"Provider {request.provider!r} is not registered"
            )
        return provider

    def generate(self, request: GenerationRequest) -> GenerationResult:
        """Run one provider call synchronously with strict response validation."""
        provider = self._resolve(request)
        response = provider.generate(
            request.prompt,
            model=request.model,
            timeout=float(request.timeout),
        )
        if not isinstance(response, ProviderResponse):
            raise ProviderUnavailable("Provider returned an invalid response object")
        if not isinstance(response.text, str):
            raise ProviderUnavailable("Provider returned non-text content")
        if response.provider != request.provider:
            raise ProviderUnavailable("Provider identity mismatch in generation response")
        if response.model != request.model:
            raise ProviderUnavailable("Provider model identity mismatch in generation response")
        return GenerationResult(
            text=response.text,
            provider=response.provider,
            model=response.model,
        )

    def submit(self, request: GenerationRequest) -> Future[GenerationResult]:
        """Submit work without blocking; reject overload rather than growing an unbounded queue."""
        self._resolve(request)
        if not self._capacity.acquire(blocking=False):
            raise OrchestratorFull("AI orchestration capacity is full")
        try:
            with self._lock:
                if self._closed:
                    raise OrchestratorClosed("Orchestrator is shut down")
                future = self._executor.submit(self.generate, request)
                self._submitted += 1
        except BaseException:
            self._capacity.release()
            raise

        def release_capacity(done: Future[GenerationResult]) -> None:
            with self._lock:
                if done.cancelled() or done.exception() is not None:
                    self._failed += 1
                else:
                    self._completed += 1
            self._capacity.release()

        future.add_done_callback(release_capacity)
        return future

    def capacity_snapshot(self) -> dict[str, int | bool]:
        """Return operational counters only; never expose prompts or generated content."""
        with self._lock:
            return {
                "max_workers": self._max_workers,
                "max_queued": self._max_queued,
                "submitted": self._submitted,
                "completed": self._completed,
                "failed": self._failed,
                "closed": self._closed,
            }

    def shutdown(self, *, wait: bool = True, cancel_pending: bool = False) -> None:
        """Stop admission and optionally cancel work that has not started."""
        with self._lock:
            self._closed = True
        self._executor.shutdown(wait=wait, cancel_futures=cancel_pending)

    def __enter__(self) -> "AIOrchestrator":
        with self._lock:
            if self._closed:
                raise OrchestratorClosed("Orchestrator is shut down")
        return self

    def __exit__(self, exc_type: Any, exc: Any, traceback: Any) -> None:
        self.shutdown()
