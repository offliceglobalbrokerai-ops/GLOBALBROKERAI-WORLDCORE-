"""Environment-backed settings with safe local defaults."""

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    environment: str = "development"
    ai_provider: str = "none"

    @classmethod
    def from_env(cls) -> "Settings":
        provider = os.getenv("WORLDCORE_AI_PROVIDER", "none").strip().lower()
        if provider not in {"none", "ollama"}:
            raise ValueError(
                "WORLDCORE_AI_PROVIDER must be 'none' or 'ollama'; "
                "paid providers are not enabled by this core"
            )
        return cls(
            environment=os.getenv("WORLDCORE_ENV", "development").strip(),
            ai_provider=provider,
        )
