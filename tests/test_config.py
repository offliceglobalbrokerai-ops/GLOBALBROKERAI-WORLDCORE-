import pytest

from worldcore.config import Settings


def test_defaults_are_local_and_disable_ai(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("WORLDCORE_AI_PROVIDER", raising=False)
    monkeypatch.delenv("WORLDCORE_ENV", raising=False)
    assert Settings.from_env() == Settings(environment="development", ai_provider="none")


def test_ollama_is_an_explicit_supported_provider(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("WORLDCORE_AI_PROVIDER", "ollama")
    assert Settings.from_env().ai_provider == "ollama"


def test_unknown_or_paid_provider_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("WORLDCORE_AI_PROVIDER", "paid-cloud")
    with pytest.raises(ValueError):
        Settings.from_env()
