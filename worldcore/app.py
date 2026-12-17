"""Local-first WORLDCORE HTTP API."""

from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, Field

from worldcore.ai.orchestrator import AIOrchestrator
from worldcore.ai.providers import OllamaProvider
from worldcore.ai.worker import TaskWorker
from worldcore.database import TaskStore
from worldcore.kernel import CapabilityPolicy, EventBus, ModuleRegistry
from worldcore.pico import MetricSeries, analyze_series
from worldcore.plugins import PluginEngine, PluginManifest


class TaskCreate(BaseModel):
    prompt: str = Field(min_length=1, max_length=100_000)
    provider: str = Field(min_length=1, max_length=100)
    model: str = Field(min_length=1, max_length=200)


class PluginCreate(BaseModel):
    plugin_id: str = Field(min_length=1, max_length=100)
    version: str = Field(min_length=1, max_length=100)
    description: str = Field(default="", max_length=500)
    permissions: list[str] = Field(default_factory=list, max_length=50)


class PluginPermission(BaseModel):
    permission: str = Field(min_length=1, max_length=100)


class PicoAnalyzeRequest(BaseModel):
    metric_id: str = Field(min_length=1, max_length=200)
    source: str = Field(min_length=1, max_length=200)
    values: list[float] = Field(min_length=1, max_length=10_000)


def create_app(
    database_path: str | Path = "data/worldcore.db",
    ai_orchestrator: AIOrchestrator | None = None,
) -> FastAPI:
    """Create an API instance with local SQLite and explicit AI provider routing."""
    application = FastAPI(
        title="GLOBALBROKERAI WORLDCORE",
        version="0.4.0",
        description="Local-first modular intelligence platform",
    )
    orchestrator = ai_orchestrator or AIOrchestrator()
    if ai_orchestrator is None:
        orchestrator.register_provider(OllamaProvider())
    application.state.task_store = TaskStore(database_path)
    application.state.ai_orchestrator = orchestrator
    application.state.module_registry = ModuleRegistry()
    application.state.capability_policy = CapabilityPolicy()
    application.state.event_bus = EventBus()
    application.state.plugin_engine = PluginEngine(
        application.state.module_registry, application.state.capability_policy
    )

    @application.get("/health", tags=["system"])
    def health() -> dict[str, str]:
        """Return process health without contacting external services."""
        return {"status": "ok", "service": "worldcore"}

    @application.get("/kernel/modules", tags=["kernel"])
    def list_kernel_modules() -> dict[str, list[dict[str, str]]]:
        registry = application.state.module_registry
        return {
            "modules": [
                {"module_id": item.module_id, "version": item.version, "state": item.state.value}
                for item in registry.list_modules()
            ]
        }

    @application.get("/plugins", tags=["plugins"])
    def list_plugins() -> dict[str, list[dict[str, object]]]:
        return {"plugins": application.state.plugin_engine.list_plugins()}

    @application.post("/plugins", status_code=201, tags=["plugins"])
    def register_plugin(payload: PluginCreate) -> dict[str, object]:
        try:
            manifest = PluginManifest(
                plugin_id=payload.plugin_id,
                version=payload.version,
                description=payload.description,
                permissions=tuple(payload.permissions),
            )
            application.state.plugin_engine.register(manifest)
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return application.state.plugin_engine.get(payload.plugin_id)

    @application.post("/plugins/{plugin_id}/enable", tags=["plugins"])
    def enable_plugin(plugin_id: str) -> dict[str, object]:
        try:
            application.state.plugin_engine.enable(plugin_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Plugin not found") from exc
        return application.state.plugin_engine.get(plugin_id)

    @application.post("/plugins/{plugin_id}/disable", tags=["plugins"])
    def disable_plugin(plugin_id: str) -> dict[str, object]:
        try:
            application.state.plugin_engine.disable(plugin_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Plugin not found") from exc
        return application.state.plugin_engine.get(plugin_id)

    @application.post("/plugins/{plugin_id}/permissions/grant", tags=["plugins"])
    def grant_plugin_permission(plugin_id: str, payload: PluginPermission) -> dict[str, object]:
        try:
            application.state.plugin_engine.grant_permission(plugin_id, payload.permission)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Plugin not found") from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return application.state.plugin_engine.get(plugin_id)

    @application.post("/plugins/{plugin_id}/permissions/revoke", tags=["plugins"])
    def revoke_plugin_permission(plugin_id: str, payload: PluginPermission) -> dict[str, object]:
        try:
            application.state.plugin_engine.revoke_permission(plugin_id, payload.permission)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Plugin not found") from exc
        return application.state.plugin_engine.get(plugin_id)

    @application.post("/pico/analyze", tags=["pico"])
    def analyze_metric(payload: PicoAnalyzeRequest) -> dict[str, object]:
        try:
            result = analyze_series(
                MetricSeries(
                    metric_id=payload.metric_id,
                    source=payload.source,
                    values=tuple(payload.values),
                )
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return result.to_dict()

    @application.get("/ai/providers", tags=["ai"])
    def list_ai_providers() -> dict[str, list[str]]:
        return {"providers": list(application.state.ai_orchestrator.available_providers())}

    @application.post("/tasks", status_code=201, tags=["tasks"])
    def create_task(payload: TaskCreate) -> dict[str, object]:
        """Persist a queued task; execution is a separate explicit operation."""
        return application.state.task_store.create_task(
            prompt=payload.prompt, provider=payload.provider, model=payload.model
        )

    @application.post("/tasks/{task_id}/run", tags=["tasks"])
    def run_task(task_id: str) -> dict[str, object]:
        """Run one queued task through the shared worker implementation."""
        store = application.state.task_store
        task = store.get_task(task_id)
        if task is None:
            raise HTTPException(status_code=404, detail="Task not found")
        if task["status"] != "queued":
            raise HTTPException(status_code=409, detail="Task is not queued")
        worker = TaskWorker(store, application.state.ai_orchestrator)
        completed = worker.run_task(task_id)
        if completed is None:
            raise HTTPException(status_code=409, detail="Task was already claimed")
        if completed["status"] == "failed":
            raise HTTPException(
                status_code=502, detail=f"AI task failed: {completed['error']}"
            )
        return completed

    @application.get("/tasks", tags=["tasks"])
    def list_tasks(limit: int = Query(default=50, ge=1, le=200)) -> dict[str, object]:
        return {"tasks": application.state.task_store.list_tasks(limit=limit)}

    @application.get("/tasks/{task_id}", tags=["tasks"])
    def get_task(task_id: str) -> dict[str, object]:
        task = application.state.task_store.get_task(task_id)
        if task is None:
            raise HTTPException(status_code=404, detail="Task not found")
        return task

    return application


app = create_app()
