""""Read-only integration of the language catalogue with AI Orchestrator and OMEGA."""
from __future__ import annotations

from typing import Any

from worldcore.ai.orchestrator import AIOrchestrator
from worldcore.language_ecosystem import get_language_catalogue, inspect_toolchains
from worldcore.omega import OmegaControlPlane
from worldcore.kernel import Kernel


class LanguageEcosystemIntegration:
    """Shared status service consumed by OMEGA, the API, and WORLDCORE IDE.

    This integration discovers local tool availability only. It never installs
    SDKs, invokes compilers, executes user code, or silently selects an AI provider.
    """

    service_id = "worldcore.language_ecosystem"
    version = "1.0.0"

    def __init__(
        self, orchestrator: AIOrchestrator, omega: OmegaControlPlane, kernel: Kernel
    ) -> None:
        self.orchestrator = orchestrator
        self.omega = omega
        self.kernel = kernel

    def snapshot(self) -> dict[str, Any]:
        toolchains = []
        for item in inspect_toolchains():
            toolchains.append({
                "group": item["group"],
                "language": item["language"],
                "tools": item["tools"],
                "available": [{"command": tool["command"]} for tool in item["available"]],
                "status": item["status"],
            })

        registry = self.omega.function_registry.validate()
        runtime = self.omega.subfunction_runtime.list_capabilities()
        providers = list(self.orchestrator.available_providers())
        modules = self.kernel.registry.list_modules()
        catalogue = get_language_catalogue()
        return {
            "service": self.service_id,
            "version": self.version,
            "catalogue": catalogue,
            "toolchains": toolchains,
            "summary": {
                "language_groups": len(catalogue),
                "language_entries": sum(len(group["languages"]) for group in catalogue),
                "toolchains_available": sum(item["status"] == "available" for item in toolchains),
                "toolchains_missing": sum(item["status"] == "not_installed" for item in toolchains),
            },
            "integrations": {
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
                    "execution_policy": "no_language_code_execution",
                },
                "worldcore_ide": {
                    "connected": True,
                    "surface": "read_only_catalogue_and_toolchain_status",
                },
            },
            "safety": {
                "installs_software": False,
                "executes_compilers": False,
                "executes_user_code": False,
                "exposes_absolute_tool_paths": False,
                "automatic_provider_fallback": False,
            },
        }
