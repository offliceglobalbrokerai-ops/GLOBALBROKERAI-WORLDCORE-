import json
from urllib.error import URLError

import pytest
from fastapi.testclient import TestClient

import worldcore.ai.providers as providers
from worldcore.ai.providers import LlamaCppProvider, ProviderUnavailable
from worldcore.app import create_app


class FakeHTTPResponse:
    def __init__(self, body: bytes):
        self.body = body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self, size=-1):
        return self.body if size < 0 else self.body[:size]


def test_llama_cpp_posts_openai_chat_payload_and_returns_text(monkeypatch):
    captured = {}

    def fake_urlopen(request, timeout):
        captured["url"] = request.full_url
        captured["timeout"] = timeout
        captured["payload"] = json.loads(request.data.decode("utf-8"))
        return FakeHTTPResponse(
            b'{"choices":[{"message":{"content":"local answer"}}]}'
        )

    monkeypatch.setattr(providers, "urlopen", fake_urlopen)
    result = LlamaCppProvider().generate("hello", model="qwen", timeout=12)

    assert captured["url"] == "http://127.0.0.1:8080/v1/chat/completions"
    assert captured["timeout"] == 12.0
    assert captured["payload"] == {
        "model": "qwen",
        "messages": [{"role": "user", "content": "hello"}],
        "stream": False,
    }
    assert result.text == "local answer"
    assert result.provider == "llama.cpp"
    assert result.model == "qwen"


@pytest.mark.parametrize("url", [
    "",
    "ftp://127.0.0.1:8080",
    "http://user:pass@127.0.0.1:8080",
    "http://127.0.0.1:8080?token=x",
    "http://127.0.0.1:bad",
])
def test_llama_cpp_rejects_invalid_base_urls(url):
    with pytest.raises(ValueError):
        LlamaCppProvider(url)


@pytest.mark.parametrize("prompt,model,timeout", [
    (" ", "qwen", 10),
    ("hello", "", 10),
    ("hello", "qwen", 0),
    ("hello", "qwen", float("inf")),
    ("hello", "qwen", True),
])
def test_llama_cpp_rejects_invalid_request_values(prompt, model, timeout):
    with pytest.raises(ValueError):
        LlamaCppProvider().generate(prompt, model=model, timeout=timeout)


@pytest.mark.parametrize("body", [
    b"not-json",
    b"{}",
    b'{"choices":[]}',
    b'{"choices":[{"message":{"content":42}}]}',
])
def test_llama_cpp_rejects_invalid_completion_payloads(monkeypatch, body):
    monkeypatch.setattr(
        providers, "urlopen", lambda request, timeout: FakeHTTPResponse(body)
    )
    with pytest.raises(ProviderUnavailable):
        LlamaCppProvider().generate("hello", model="qwen")


def test_llama_cpp_maps_connection_errors(monkeypatch):
    def fail(request, timeout):
        raise URLError("offline")

    monkeypatch.setattr(providers, "urlopen", fail)
    with pytest.raises(ProviderUnavailable, match="request failed"):
        LlamaCppProvider().generate("hello", model="qwen")


def test_llama_cpp_rejects_oversized_response(monkeypatch):
    body = b"x" * (LlamaCppProvider._MAX_RESPONSE_BYTES + 1)
    monkeypatch.setattr(
        providers, "urlopen", lambda request, timeout: FakeHTTPResponse(body)
    )
    with pytest.raises(ProviderUnavailable, match="size limit"):
        LlamaCppProvider().generate("hello", model="qwen")



def test_api_registers_llama_cpp_only_when_operator_configures_it(tmp_path, monkeypatch):
    monkeypatch.setenv("WORLDCORE_LLAMACPP_BASE_URL", "http://127.0.0.1:8080")
    client = TestClient(create_app(tmp_path / "llama-api.sqlite3"))

    response = client.get("/ai/providers")

    assert response.status_code == 200
    assert response.json()["providers"] == ["llama.cpp", "ollama"]
