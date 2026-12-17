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
