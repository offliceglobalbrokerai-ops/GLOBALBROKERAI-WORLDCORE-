"""Tests for bounded asynchronous AI orchestration."""

from dataclasses import dataclass
from threading import Event

import pytest

from worldcore.ai.orchestrator import (
    AIOrchestrator,
    GenerationRequest,
    NoProviderConfigured,
)
from worldcore.ai.providers import ProviderResponse
from worldcore.compute import FabricFull


@dataclass
class BlockingProvider:
    started: Event
    release: Event
    name: str = "local-blocking"

    def generate(self, prompt, *, model, timeout=60.0):
        self.started.set()
        assert self.release.wait(timeout=3)
        return ProviderResponse(
            text=f"{model}:{prompt}", provider=self.name, model=model
        )


def test_async_orchestrator_bounds_active_and_queued_requests():
    started = Event()
    release = Event()
    orchestrator = AIOrchestrator(max_workers=1, max_queued=1)
    orchestrator.register_provider(BlockingProvider(started, release))
    request = GenerationRequest("task", "local-blocking", "tiny")
    try:
        first = orchestrator.submit(request)
        assert started.wait(timeout=2)
        second = orchestrator.submit(request)
        with pytest.raises(FabricFull):
            orchestrator.submit(request)
        snapshot = orchestrator.capacity_snapshot()
        assert snapshot["max_workers"] == 1
        assert snapshot["max_queued"] == 1
        assert snapshot["in_flight"] == 2
        release.set()
        assert first.result(timeout=3).text == "tiny:task"
        assert second.result(timeout=3).text == "tiny:task"
    finally:
        release.set()
        orchestrator.shutdown()


def test_async_orchestrator_rejects_unknown_provider_before_queueing():
    orchestrator = AIOrchestrator(max_workers=1, max_queued=1)
    try:
        with pytest.raises(NoProviderConfigured):
            orchestrator.submit(GenerationRequest("task", "missing", "tiny"))
        assert orchestrator.capacity_snapshot()["in_flight"] == 0
    finally:
        orchestrator.shutdown()


def test_orchestrator_rejects_non_finite_timeout():
    orchestrator = AIOrchestrator()
    try:
        with pytest.raises(ValueError):
            orchestrator.generate(
                GenerationRequest("task", "local", "tiny", timeout=float("nan"))
            )
    finally:
        orchestrator.shutdown()
