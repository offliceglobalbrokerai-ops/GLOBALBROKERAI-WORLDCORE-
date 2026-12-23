from concurrent.futures import CancelledError
from dataclasses import dataclass
from threading import Event

import pytest

from worldcore.ai.orchestrator import (
    AIOrchestrator,
    GenerationRequest,
    NoProviderConfigured,
    OrchestratorClosed,
    OrchestratorFull,
)
from worldcore.ai.providers import ProviderResponse


@dataclass
class FakeProvider:
    name: str = "local-test"
    entered: Event | None = None
    release: Event | None = None
    model_override: str | None = None

    def generate(self, prompt: str, *, model: str, timeout: float = 60.0) -> ProviderResponse:
        if self.entered is not None:
            self.entered.set()
        if self.release is not None:
            assert self.release.wait(timeout=2)
        return ProviderResponse(
            text=f"{model}:{prompt}",
            provider=self.name,
            model=self.model_override or model,
        )


def test_provider_must_be_selected_and_registered() -> None:
    orchestrator = AIOrchestrator()
    try:
        with pytest.raises(NoProviderConfigured):
            orchestrator.generate(GenerationRequest("hello", "ollama", "tiny"))
        orchestrator.register_provider(FakeProvider())
        with pytest.raises(NoProviderConfigured):
            orchestrator.generate(GenerationRequest("hello", "cloud", "model"))
    finally:
        orchestrator.shutdown()


def test_generate_routes_only_to_named_provider() -> None:
    orchestrator = AIOrchestrator()
    try:
        orchestrator.register_provider(FakeProvider())
        result = orchestrator.generate(GenerationRequest("hello", "local-test", "tiny"))
        assert result.text == "tiny:hello"
        assert result.provider == "local-test"
        assert orchestrator.available_providers() == ("local-test",)
    finally:
        orchestrator.shutdown()


def test_invalid_requests_are_rejected() -> None:
    orchestrator = AIOrchestrator()
    try:
        orchestrator.register_provider(FakeProvider())
        for request in (
            GenerationRequest("  ", "local-test", "tiny"),
            GenerationRequest("hello", "local-test", "tiny", timeout=0),
            GenerationRequest("hello", "local-test", "tiny", timeout=float("inf")),
            GenerationRequest("hello", "local-test", "tiny", timeout=True),
            GenerationRequest("hello", "local-test", ""),
        ):
            with pytest.raises(ValueError):
                orchestrator.generate(request)
    finally:
        orchestrator.shutdown()


def test_duplicate_provider_is_rejected() -> None:
    orchestrator = AIOrchestrator()
    try:
        orchestrator.register_provider(FakeProvider())
        with pytest.raises(ValueError):
            orchestrator.register_provider(FakeProvider())
    finally:
        orchestrator.shutdown()


@pytest.mark.parametrize(
    ("max_workers", "max_queued"),
    [(0, 0), (1, -1), (True, 1), (1, False)],
)
def test_invalid_capacity_is_rejected(max_workers: int, max_queued: int) -> None:
    with pytest.raises(ValueError):
        AIOrchestrator(max_workers=max_workers, max_queued=max_queued)


def test_submit_returns_future_and_tracks_success() -> None:
    orchestrator = AIOrchestrator(max_workers=1, max_queued=1)
    try:
        orchestrator.register_provider(FakeProvider())
        callback_finished = Event()
        future = orchestrator.submit(
            GenerationRequest("hello", "local-test", "tiny")
        )
        future.add_done_callback(lambda _: callback_finished.set())
        result = future.result(timeout=2)
        assert callback_finished.wait(timeout=2)
        assert result.text == "tiny:hello"
        snapshot = orchestrator.capacity_snapshot()
        assert snapshot["submitted"] == 1
        assert snapshot["completed"] == 1
        assert snapshot["failed"] == 0
    finally:
        orchestrator.shutdown()


def test_capacity_is_bounded_and_released_after_completion() -> None:
    entered = Event()
    release = Event()
    orchestrator = AIOrchestrator(max_workers=1, max_queued=0)
    orchestrator.register_provider(FakeProvider(entered=entered, release=release))
    try:
        first = orchestrator.submit(GenerationRequest("one", "local-test", "tiny"))
        assert entered.wait(timeout=2)
        with pytest.raises(OrchestratorFull):
            orchestrator.submit(GenerationRequest("two", "local-test", "tiny"))
        release.set()
        assert first.result(timeout=2).text == "tiny:one"
        assert orchestrator.submit(
            GenerationRequest("three", "local-test", "tiny")
        ).result(timeout=2).text == "tiny:three"
    finally:
        release.set()
        orchestrator.shutdown()


def test_pending_work_can_be_cancelled_on_shutdown() -> None:
    entered = Event()
    release = Event()
    orchestrator = AIOrchestrator(max_workers=1, max_queued=1)
    orchestrator.register_provider(FakeProvider(entered=entered, release=release))
    first = orchestrator.submit(GenerationRequest("one", "local-test", "tiny"))
    assert entered.wait(timeout=2)
    second = orchestrator.submit(GenerationRequest("two", "local-test", "tiny"))
    orchestrator.shutdown(wait=False, cancel_pending=True)
    release.set()
    assert first.result(timeout=2).text == "tiny:one"
    with pytest.raises(CancelledError):
        second.result(timeout=2)
    with pytest.raises(OrchestratorClosed):
        orchestrator.submit(GenerationRequest("three", "local-test", "tiny"))


def test_provider_response_identity_is_checked() -> None:
    orchestrator = AIOrchestrator()
    try:
        orchestrator.register_provider(FakeProvider(model_override="different"))
        from worldcore.ai.providers import ProviderUnavailable

        with pytest.raises(ProviderUnavailable, match="model identity"):
            orchestrator.generate(GenerationRequest("hello", "local-test", "tiny"))
    finally:
        orchestrator.shutdown()


def test_generation_is_rejected_after_shutdown() -> None:
    orchestrator = AIOrchestrator()
    orchestrator.register_provider(FakeProvider())
    orchestrator.shutdown()
    with pytest.raises(OrchestratorClosed):
        orchestrator.generate(GenerationRequest("hello", "local-test", "tiny"))



def test_malformed_provider_response_is_rejected_at_boundary() -> None:
    class MalformedProvider:
        name = "malformed"

        def generate(self, prompt: str, *, model: str, timeout: float = 60.0):
            return None

    from worldcore.ai.providers import ProviderUnavailable

    orchestrator = AIOrchestrator()
    try:
        orchestrator.register_provider(MalformedProvider())
        with pytest.raises(ProviderUnavailable, match="invalid response object"):
            orchestrator.generate(GenerationRequest("hello", "malformed", "tiny"))
    finally:
        orchestrator.shutdown()
