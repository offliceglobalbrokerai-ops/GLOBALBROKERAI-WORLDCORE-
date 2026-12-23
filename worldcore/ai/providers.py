"""Provider contracts and explicit local Ollama adapter."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Protocol
from urllib.error import URLError
from urllib.request import Request, urlopen


@dataclass(frozen=True)
class ProviderResponse:
    text: str
    provider: str
    model: str


class AIProvider(Protocol):
    name: str

    def generate(self, prompt: str, *, model: str, timeout: float = 60.0) -> ProviderResponse:
        """Generate text or raise a provider-specific exception."""


class ProviderUnavailable(RuntimeError):
    """Raised when an explicitly selected provider cannot be reached."""


class OllamaProvider:
    """Minimal Ollama HTTP adapter. It is never selected implicitly."""

    name = "ollama"

    def __init__(self, base_url: str = "http://127.0.0.1:11434") -> None:
        self.base_url = base_url.rstrip("/")

    def generate(self, prompt: str, *, model: str, timeout: float = 60.0) -> ProviderResponse:
        payload = json.dumps({
            "model": model,
            "prompt": prompt,
            "stream": False,
        }).encode("utf-8")
        request = Request(
            f"{self.base_url}/api/generate",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urlopen(request, timeout=timeout) as response:
                data = json.loads(response.read().decode("utf-8"))
        except (URLError, TimeoutError, OSError, ValueError) as exc:
            raise ProviderUnavailable(f"Ollama request failed: {exc}") from exc
        text = data.get("response")
        if not isinstance(text, str):
            raise ProviderUnavailable("Ollama returned an invalid response payload")
        return ProviderResponse(text=text, provider=self.name, model=model)


class LlamaCppProvider:
    """Explicit llama.cpp server adapter using its OpenAI-compatible chat API.

    The endpoint is configured by the operator. This adapter does not discover
    servers, start processes, stream responses, or fall back to another provider.
    """

    name = "llama.cpp"
    _MAX_RESPONSE_BYTES = 4 * 1024 * 1024

    def __init__(self, base_url: str = "http://127.0.0.1:8080") -> None:
        from urllib.parse import urlsplit

        if not isinstance(base_url, str) or not base_url.strip():
            raise ValueError("base_url must be a non-empty HTTP(S) URL")
        parsed = urlsplit(base_url.strip())
        if (
            parsed.scheme not in {"http", "https"}
            or not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError("base_url must be an HTTP(S) URL without credentials, query or fragment")
        try:
            parsed.port
        except ValueError as exc:
            raise ValueError("base_url contains an invalid port") from exc
        self.base_url = base_url.strip().rstrip("/")

    def generate(self, prompt: str, *, model: str, timeout: float = 60.0) -> ProviderResponse:
        import math

        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("prompt must not be empty")
        if not isinstance(model, str) or not model.strip():
            raise ValueError("model must not be empty")
        if (
            isinstance(timeout, bool)
            or not isinstance(timeout, (int, float))
            or not math.isfinite(timeout)
            or timeout <= 0
        ):
            raise ValueError("timeout must be a finite positive number")

        payload = json.dumps({
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "stream": False,
        }).encode("utf-8")
        request = Request(
            f"{self.base_url}/v1/chat/completions",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urlopen(request, timeout=float(timeout)) as response:
                raw = response.read(self._MAX_RESPONSE_BYTES + 1)
            if len(raw) > self._MAX_RESPONSE_BYTES:
                raise ProviderUnavailable("llama.cpp response exceeded the size limit")
            data = json.loads(raw.decode("utf-8"))
        except ProviderUnavailable:
            raise
        except (URLError, TimeoutError, OSError, UnicodeDecodeError, ValueError) as exc:
            raise ProviderUnavailable(f"llama.cpp request failed: {exc}") from exc

        try:
            choices = data["choices"]
            message = choices[0]["message"]
            text = message["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise ProviderUnavailable("llama.cpp returned an invalid chat completion") from exc
        if not isinstance(text, str):
            raise ProviderUnavailable("llama.cpp returned non-text message content")
        return ProviderResponse(text=text, provider=self.name, model=model)
