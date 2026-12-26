"""Read-only integration of Web Development Engine with OMEGA and AI Orchestrator."""
from __future__ import annotations

from typing import Any

from worldcore.ai.orchestrator import AIOrchestrator
from worldcore.kernel import Kernel
from worldcore.omega import OmegaControlPlane
from worldcore.web_development import get_web_development_snapshot


class WebDevelopmentIntegration:
    """Expose the web-development catalogue with explicit platform connections.

    This adapter is intentionally observational. It does not install toolchains,
    execute compilers, run user code, start databases, or grant Kernel capabilities.
    OMEGA supervises the integration; Kernel remains the enforcement boundary.
    """

    service_id = "worldcore.web_development"
    version = "1.0.0"

    def __init__(
        self, orchestrator: AIOrchestrator, omega: OmegaControlPlane, kernel: Kernel
    ) -> None:
        self.orchestrator = orchestrator
        self.omega = omega
        self.kernel = kernel

    def snapshot(self) -> dict[str, Any]:
        snapshot = get_web_development_snapshot()
        providers = list(self.orchestrator.available_providers())
        registry = self.omega.function_registry.validate()
        runtime = self.omega.subfunction_runtime.list_capabilities()
        modules = self.kernel.registry.list_modules()

        snapshot["integrations"] = {
            "ai_orchestrator": {
                "connected": True,
                "provider_count": len(providers),
                "providers": providers,
                "routing": "explicit_provider_selection_only",
            },
            "omega": {
                "connected": True,
                "parent_function_id": registry["parent_function_id"],
                "registered_subfunctions": registry["subfunction_count"],
                "implemented_subfunctions": runtime["implemented"],
                "adapter_connected": runtime["adapter_connected"],
                "adapter_binding_pending": runtime["adapter_binding_pending"],
                "authority": "OMEGA_supervises; kernel_enforces",
            },
            "kernel": {
                "connected": True,
                "module_count": len(modules),
                "execution_policy": "catalogue_and_toolchain_discovery_only",
            },
            "worldcore_ide": {
                "connected": False,
                "surface_available": True,
                "surface": "read_only_catalogue_and_toolchain_status",
                "connection_mode": "consumer_endpoint",
            },
        }
        snapshot["safety"].update(
            {
                "automatic_provider_fallback": False,
                "kernel_execution_capability_granted": False,
                "external_dispatch_enabled": False,
            }
        )
        return snapshot
