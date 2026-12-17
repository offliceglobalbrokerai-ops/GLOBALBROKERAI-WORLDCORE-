"""Minimal, dependency-light WORLDCORE API."""

from fastapi import FastAPI

from worldcore.kernel import CapabilityPolicy, EventBus, ModuleRegistry

module_registry = ModuleRegistry()
capability_policy = CapabilityPolicy()
event_bus = EventBus()

app = FastAPI(
    title="GLOBALBROKERAI WORLDCORE",
    version="0.2.0",
    description="Local-first modular intelligence platform",
)


@app.get("/health", tags=["system"])
def health() -> dict[str, str]:
    """Return process health without contacting external services."""
    return {"status": "ok", "service": "worldcore"}


@app.get("/kernel/modules", tags=["kernel"])
def list_kernel_modules() -> dict[str, list[dict[str, str]]]:
    """List registered modules; registration is in-memory in this milestone."""
    return {
        "modules": [
            {
                "module_id": item.module_id,
                "version": item.version,
                "state": item.state.value,
            }
            for item in module_registry.list_modules()
        ]
    }
