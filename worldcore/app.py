"""Minimal, dependency-light WORLDCORE API."""

from fastapi import FastAPI

app = FastAPI(
    title="GLOBALBROKERAI WORLDCORE",
    version="0.1.0",
    description="Local-first modular intelligence platform",
)


@app.get("/health", tags=["system"])
def health() -> dict[str, str]:
    """Return process health without contacting external services."""
    return {"status": "ok", "service": "worldcore"}
