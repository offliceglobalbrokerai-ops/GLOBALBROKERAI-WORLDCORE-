"""Explicit-provider AI orchestration with no paid or implicit fallback."""

from __future__ import annotations

from dataclasses import dataclass

from worldcore.ai.providers import AIProvider, ProviderUnavailable
from worldcore.ai.subfunction_registry import SubfunctionRegistry


class SubfunctionNotReady(RuntimeError):
    """The requested catalogue entry is not verified for orchestration."""


class NoProviderConfigured(RuntimeError):
    """No provider was explicitly selected for this request."""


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
    """Routes a request only to its named provider; never silently falls back."""

    def __init__(self) -> None:
        self._providers: dict[str, AIProvider] = {}
        # A built-in deterministic validator is registered as trusted application code.
        # It remains non-executable until ORC-0003 is verified in the evidence registry.
        from worldcore.ai.capabilities import validate_intake_request

        self.register_subfunction_handler("ORC-0003", validate_intake_request)

    def attach_subfunction_registry(self, registry: SubfunctionRegistry) -> None:
        """Attach OMEGA-governed evidence registry; no function is executed here."""
        self._subfunction_registry = registry

    def list_subfunctions(self, *, area_id: str | None = None, status: str | None = None, limit: int = 100, offset: int = 0) -> list[dict[str, object]]:
        registry = getattr(self, "_subfunction_registry", None)
        if registry is None:
            raise RuntimeError("Subfunction registry is not attached")
        return registry.list(area_id=area_id, status=status, limit=limit, offset=offset)

    def set_subfunction_status(self, subfunction_id: str, status: str, *, actor_id: str, implementation_ref: str | None = None, test_ref: str | None = None, details: dict[str, object] | None = None) -> dict[str, object] | None:
        registry = getattr(self, "_subfunction_registry", None)
        if registry is None:
            raise RuntimeError("Subfunction registry is not attached")
        return registry.set_status(subfunction_id, status, actor_id=actor_id, implementation_ref=implementation_ref, test_ref=test_ref, details=details)

    def require_verified_subfunction(self, subfunction_id: str) -> dict[str, object]:
        """Resolve only verified entries; execution still requires an approved handler."""
        registry = getattr(self, "_subfunction_registry", None)
        if registry is None:
            raise RuntimeError("Subfunction registry is not attached")
        item = registry.get(subfunction_id)
        if item is None:
            raise KeyError(subfunction_id)
        if item["status"] != "verified":
            raise SubfunctionNotReady(f"{subfunction_id} is {item['status']}; verified evidence is required")
        return item

    def register_subfunction_handler(self, subfunction_id: str, handler: object) -> None:
        """Register trusted application code for one catalogue entry."""
        from worldcore.ai.handler_registry import SubfunctionHandlerRegistry

        registry = getattr(self, "_handler_registry", None)
        if registry is None:
            registry = SubfunctionHandlerRegistry(self)
            self._handler_registry = registry
        registry.register(subfunction_id, handler)

    def available_subfunction_handlers(self) -> tuple[str, ...]:
        registry = getattr(self, "_handler_registry", None)
        return registry.available() if registry is not None else ()

    def execute_subfunction(self, subfunction_id: str, payload: dict[str, object]) -> dict[str, object]:
        """Execute one allowlisted handler after checking current verified evidence."""
        from worldcore.ai.handler_registry import SubfunctionHandlerRegistry

        registry = getattr(self, "_handler_registry", None)
        if registry is None:
            registry = SubfunctionHandlerRegistry(self)
            self._handler_registry = registry
        return registry.execute(subfunction_id, payload)

    def register_provider(self, provider: AIProvider) -> None:
        if not provider.name or provider.name in self._providers:
            raise ValueError(f"Provider already registered or has an empty name: {provider.name!r}")
        self._providers[provider.name] = provider

    def available_providers(self) -> tuple[str, ...]:
        return tuple(sorted(self._providers))

    def generate(self, request: GenerationRequest) -> GenerationResult:
        if not request.prompt.strip():
            raise ValueError("Prompt must not be empty")
        if not request.provider:
            raise NoProviderConfigured("Select a provider explicitly; no default provider is configured")
        if request.timeout <= 0:
            raise ValueError("Timeout must be greater than zero")
        provider = self._providers.get(request.provider)
        if provider is None:
            raise NoProviderConfigured(f"Provider {request.provider!r} is not registered")
        response = provider.generate(
            request.prompt,
            model=request.model,
            timeout=request.timeout,
        )
        if response.provider != request.provider:
            raise ProviderUnavailable("Provider identity mismatch in generation response")
        return GenerationResult(
            text=response.text,
            provider=response.provider,
            model=response.model,
        )
