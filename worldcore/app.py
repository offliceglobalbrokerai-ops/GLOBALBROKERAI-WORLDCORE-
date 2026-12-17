"""Local-first WORLDCORE HTTP API."""

from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, Field

from worldcore.database import TaskStore
from worldcore.kernel import CapabilityPolicy, EventBus, ModuleRegistry


class TaskCreate(BaseModel):
    prompt: str = Field(min_length=1, max_length=100_000)
    provider: str = Field(min_length=1, max_length=100)
    model: str = Field(min_length=1, max_length=200)


def create_app(database_path: str | Path = "data/worldcore.db") -> FastAPI:
    """Create an API instance with an isolated, local SQLite task store."""
    application = FastAPI(
        title="GLOBALBROKERAI WORLDCORE",
        version="0.3.0",
        description="Local-first modular intelligence platform",
    )
    application.state.task_store = TaskStore(database_path)
    application.state.module_registry = ModuleRegistry()
    application.state.capability_policy = CapabilityPolicy()
    application.state.event_bus = EventBus()

    @application.get("/health", tags=["system"])
    def health() -> dict[str, str]:
        """Return process health without contacting external services."""
        return {"status": "ok", "service": "worldcore"}

    @application.get("/kernel/modules", tags=["kernel"])
    def list_kernel_modules() -> dict[str, list[dict[str, str]]]:
        registry = application.state.module_registry
        return {
            "modules": [
                {
                    "module_id": item.module_id,
                    "version": item.version,
                    "state": item.state.value,
                }
                for item in registry.list_modules()
            ]
        }

    @application.post("/tasks", status_code=201, tags=["tasks"])
    def create_task(payload: TaskCreate) -> dict[str, object]:
        """Persist a queued task; this endpoint does not execute an AI model."""
        return application.state.task_store.create_task(
            prompt=payload.prompt,
            provider=payload.provider,
            model=payload.model,
        )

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
