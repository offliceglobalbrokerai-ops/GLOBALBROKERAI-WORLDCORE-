"""Small, deterministic built-in AI Orchestrator capabilities."""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any


MAX_PROMPT_LENGTH = 100_000


def validate_intake_request(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Validate and normalize an explicit text-generation request.

    This validates data only. It does not call a provider, enqueue work, or access
    external systems.
    """
    prompt = payload.get("prompt")
    provider = payload.get("provider")
    model = payload.get("model")
    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError("prompt must be a non-empty string")
    if len(prompt) > MAX_PROMPT_LENGTH:
        raise ValueError(f"prompt must not exceed {MAX_PROMPT_LENGTH} characters")
    if not isinstance(provider, str) or not provider.strip():
        raise ValueError("provider must be selected explicitly")
    if not isinstance(model, str) or not model.strip():
        raise ValueError("model must be selected explicitly")
    return {
        "prompt": prompt.strip(),
        "provider": provider.strip(),
        "model": model.strip(),
        "valid": True,
    }
