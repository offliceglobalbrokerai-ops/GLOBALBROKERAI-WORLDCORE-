"""Tests for the explicit local llama.cpp provider adapter."""

import json

import pytest

from worldcore.ai.providers import (
    LlamaCppServerProvider,
    ProviderUnavailable,
)


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return json.dumps(self.payload).encode("utf-8")


def test_llama_cpp_provider_posts_openai_compatible_chat(monkeypatch):
    seen = {}

    def fake_urlopen(request, timeout):
        seen["url"] = request.full_url
        seen["body"] = json.loads(request.data.decode("utf-8"))
        seen["timeout"] = timeout
        return FakeResponse({"choices": [{"message": {"content": "ready"}}]})

    monkeypatch.setattr("worldcore.ai.providers.urlopen", fake_urlopen)
    provider = LlamaCppServerProvider()
    result = provider.generate("hello", model="local-model", timeout=12)

    assert result.text == "ready"
    assert result.provider == "llama.cpp"
    assert result.model == "local-model"
    assert seen["url"] == "http://127.0.0.1:8088/v1/chat/completions"
    assert seen["body"]["messages"] == [{"role": "user", "content": "hello"}]
    assert seen["body"]["stream"] is False
    assert seen["timeout"] == 12.0


def test_llama_cpp_provider_rejects_invalid_endpoint():
    for endpoint in ("", "localhost:8088", "ftp://localhost/model", "http://user:pass@localhost"):
        with pytest.raises(ValueError):
            LlamaCppServerProvider(endpoint)


@pytest.mark.parametrize(
    ("prompt", "model", "timeout"),
    [("", "model", 1), ("hello", "", 1), ("hello", "model", 0), ("hello", "model", float("inf"))],
)
def test_llama_cpp_provider_rejects_invalid_request(prompt, model, timeout):
    provider = LlamaCppServerProvider()
    with pytest.raises(ValueError):
        provider.generate(prompt, model=model, timeout=timeout)


def test_llama_cpp_provider_rejects_malformed_response(monkeypatch):
    monkeypatch.setattr(
        "worldcore.ai.providers.urlopen",
        lambda request, timeout: FakeResponse({"unexpected": []}),
    )
    with pytest.raises(ProviderUnavailable, match="invalid chat completion"):
        LlamaCppServerProvider().generate("hello", model="local-model")
