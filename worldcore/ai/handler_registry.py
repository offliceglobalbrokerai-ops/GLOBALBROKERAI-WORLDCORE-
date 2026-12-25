"""Allowlisted execution for verified AI Orchestrator subfunctions.

Handlers are ordinary in-process Python callables registered by trusted application
code. This module never imports code from catalogue metadata or evaluates strings.
"""
from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from typing import Any

from worldcore.ai.orchestrator import AIOrchestrator


SubfunctionHandler = Callable[[Mapping[str, Any]], Mapping[str, Any]]


class SubfunctionHandlerRegistry:
    """Dispatch only explicitly registered handlers for verified catalogue entries."""

    def __init__(self, orchestrator: AIOrchestrator) -> None:
        self.orchestrator = orchestrator
        self._handlers: dict[str, SubfunctionHandler] = {}

    def register(self, subfunction_id: str, handler: SubfunctionHandler) -> None:
        if not isinstance(subfunction_id, str) or not subfunction_id.strip():
            raise ValueError("subfunction_id is required")
        if not callable(handler):
            raise TypeError("handler must be callable")
        if subfunction_id in self._handlers:
            raise ValueError(f"Handler already registered: {subfunction_id}")
        self._handlers[subfunction_id] = handler

    def available(self) -> tuple[str, ...]:
        return tuple(sorted(self._handlers))

    def execute(
        self, subfunction_id: str, payload: Mapping[str, Any]
    ) -> dict[str, Any]:
        if not isinstance(payload, Mapping):
            raise TypeError("payload must be a mapping")
        # Verification is checked at dispatch time, not only at registration time.
        self.orchestrator.require_verified_subfunction(subfunction_id)
        handler = self._handlers.get(subfunction_id)
        if handler is None:
            raise KeyError(f"No trusted handler registered for {subfunction_id}")
        result = handler(dict(payload))
        if not isinstance(result, Mapping):
            raise TypeError("subfunction handler must return a mapping")
        normalized = dict(result)
        # Enforce a portable, data-only result contract. No custom objects or code.
        try:
            json.dumps(normalized, allow_nan=False)
        except (TypeError, ValueError) as exc:
            raise TypeError("subfunction result must contain JSON-safe values") from exc
        return normalized
