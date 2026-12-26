from __future__ import annotations

from dataclasses import dataclass

import pytest

from worldcore.ai.orchestrator import (
    AIOrchestrator,
    GenerationRequest,
    NoProviderConfigured,
)
from worldcore.ai.providers import ProviderResponse
from worldcore.kernel.capabilities import CapabilityPolicy
from worldcore.kernel.registry import ModuleRegistry
from worldcore.plugins.engine import PluginEngine, PluginManifest


@dataclass
class LocalProvider:
    name: str = "local-contract-test"

    def generate(self, prompt: str, *, model: str, timeout: float = 60.0):
        return ProviderResponse(
            text=f"{model}:{prompt}", provider=self.name, model=model
        )


def test_orchestrator_requires_explicit_provider_and_never_falls_back():
    orchestrator = AIOrchestrator()
    orchestrator.register_provider(LocalProvider())

    with pytest.raises(NoProviderConfigured):
        orchestrator.generate(
            GenerationRequest(prompt="hello", provider="", model="local-model")
        )
    with pytest.raises(NoProviderConfigured):
        orchestrator.generate(
            GenerationRequest(
                prompt="hello", provider="unconfigured-provider", model="model"
            )
        )

    result = orchestrator.generate(
        GenerationRequest(
            prompt="hello", provider="local-contract-test", model="local-model"
        )
    )
    assert result.provider == "local-contract-test"
    assert result.text == "local-model:hello"


def test_kernel_capability_policy_is_deny_by_default_and_revocable():
    policy = CapabilityPolicy()

    assert policy.is_allowed("sample.plugin", "storage.read") is False
    assert policy.grant("sample.plugin", "storage.read") is True
    assert policy.is_allowed("sample.plugin", "storage.read") is True
    assert policy.revoke("sample.plugin", "storage.read") is True
    assert policy.is_allowed("sample.plugin", "storage.read") is False


def test_plugin_requires_enablement_declared_permission_and_explicit_grant():
    policy = CapabilityPolicy()
    engine = PluginEngine(ModuleRegistry(), policy)
    engine.register(
        PluginManifest(
            plugin_id="sample.plugin",
            version="1.0.0",
            permissions=("storage.read",),
        )
    )

    with pytest.raises(PermissionError, match="not enabled"):
        engine.require_permission("sample.plugin", "storage.read")

    engine.enable("sample.plugin")
    with pytest.raises(PermissionError, match="not granted"):
        engine.require_permission("sample.plugin", "storage.read")
    with pytest.raises(ValueError, match="not declared"):
        engine.grant_permission("sample.plugin", "network.connect")

    engine.grant_permission("sample.plugin", "storage.read")
    engine.require_permission("sample.plugin", "storage.read")
    assert policy.is_allowed("sample.plugin", "storage.read") is True

    engine.revoke_permission("sample.plugin", "storage.read")
    with pytest.raises(PermissionError, match="not granted"):
        engine.require_permission("sample.plugin", "storage.read")
