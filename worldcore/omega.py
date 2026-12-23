"""OMEGA supervisory control plane for WORLDCORE module lifecycle."""

from __future__ import annotations

from typing import Any

from worldcore.kernel import Kernel, ModuleState


class OmegaControlPlane:
    """Central, persistent control surface over the kernel's declarative modules.

    OMEGA is the supervisory authority for lifecycle requests made through its
    API. The kernel remains the enforcement and persistence mechanism. Neither
    layer imports or executes module code.
    """

    module_id = "worldcore.omega"
    version = "1.0.0"

    def __init__(self, kernel: Kernel) -> None:
        self.kernel = kernel
        current = kernel.registry.get(self.module_id)
        if current is None:
            current = kernel.register_module(self.module_id, self.version)
        if current.state is not ModuleState.ENABLED:
            kernel.enable_module(self.module_id)

    def status(self) -> dict[str, Any]:
        """Return operational state without implying deployment certification."""
        authority = self.kernel.registry.get(self.module_id)
        if authority is None or authority.state is not ModuleState.ENABLED:
            raise RuntimeError("OMEGA control authority is not enabled")

        health = self.kernel.health.report()
        modules = self.kernel.list_modules()
        return {
            "authority": {
                "module_id": self.module_id,
                "version": self.version,
                "state": authority.state.value,
            },
            "health": health,
            "modules": [
                {
                    "module_id": item.module_id,
                    "version": item.version,
                    "state": item.state.value,
                    "dependencies": list(item.dependencies),
                }
                for item in modules
            ],
            "module_count": len(modules),
            "enabled_count": sum(item.state is ModuleState.ENABLED for item in modules),
            "readiness": "development",
            "production_ready": False,
            "execution_mode": "declarative_metadata_only",
        }

    def enable_module(self, module_id: str):
        """Enable a registered module under OMEGA's supervisory authority."""
        self._require_authority()
        self._reject_self_control(module_id)
        return self.kernel.enable_module(module_id)

    def disable_module(self, module_id: str):
        """Disable a registered module under OMEGA's supervisory authority."""
        self._require_authority()
        self._reject_self_control(module_id)
        return self.kernel.disable_module(module_id)

    def _require_authority(self) -> None:
        authority = self.kernel.registry.get(self.module_id)
        if authority is None or authority.state is not ModuleState.ENABLED:
            raise RuntimeError("OMEGA control authority is not enabled")

    def _reject_self_control(self, module_id: str) -> None:
        if module_id == self.module_id:
            raise ValueError("OMEGA cannot disable or reconfigure its own control authority")
