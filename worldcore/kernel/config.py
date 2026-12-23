"""Validated persistent kernel configuration (non-secret operational settings only)."""
from __future__ import annotations

import re
from contextlib import nullcontext
from datetime import UTC, datetime
from typing import Any, Callable

_KEY = re.compile(r"^[a-z][a-z0-9]*(?:[._-][a-z0-9]+)*$")
_FORBIDDEN = ("secret", "password", "token", "credential", "private", "api_key", "apikey")
_MAX_VALUE_BYTES = 8192


class KernelConfigManager:
    """Stores small JSON settings; credentials and secret material are rejected."""

    def __init__(
        self, store: Any,
        mutation_commit: Callable[[tuple, str, dict[str, object]], bool] | None = None,
        access_lock: Any | None = None,
    ) -> None:
        self.store = store
        self.mutation_commit = mutation_commit
        self.access_lock = access_lock

    @staticmethod
    def _validate_key(key: str) -> None:
        if not isinstance(key, str) or len(key) > 100 or not _KEY.fullmatch(key):
            raise ValueError("configuration key must be a lowercase identifier")
        if any(part in key for part in _FORBIDDEN):
            raise ValueError("secret or credential material must not be stored in kernel config")

    @classmethod
    def _validate_value(cls, value: object) -> None:
        import json
        try:
            encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
        except (TypeError, ValueError) as exc:
            raise ValueError("configuration value must be finite JSON data") from exc
        if len(encoded.encode("utf-8")) > _MAX_VALUE_BYTES:
            raise ValueError("configuration value exceeds 8 KiB")
        def inspect(item: object) -> None:
            if isinstance(item, dict):
                for key, child in item.items():
                    lowered = str(key).lower()
                    if any(part in lowered for part in _FORBIDDEN):
                        raise ValueError("secret-like fields are not allowed in kernel config")
                    inspect(child)
            elif isinstance(item, list):
                for child in item:
                    inspect(child)
            elif isinstance(item, str):
                lowered = item.lower()
                if lowered.startswith(("bearer ", "ghp_", "github_pat_", "sk-")):
                    raise ValueError("credential-like values are not allowed in kernel config")
        inspect(value)

    def set(self, key: str, value: object) -> dict[str, object]:
        with self.access_lock if self.access_lock is not None else nullcontext():
            self._validate_key(key)
            self._validate_value(value)
            updated_at = datetime.now(UTC).isoformat()
            if self.mutation_commit is None:
                self.store.save_config(key, value, updated_at)
            else:
                self.mutation_commit(
                    ("save_config", key, value, updated_at),
                    "kernel.config.updated",
                    {"key": key},
                )
            result = self.store.get_config(key)
            if result is None:
                raise RuntimeError("configuration write could not be read back")
            return result

    def get(self, key: str) -> dict[str, object] | None:
        with self.access_lock if self.access_lock is not None else nullcontext():
            self._validate_key(key)
            return self.store.get_config(key)

    def list(self) -> list[dict[str, object]]:
        with self.access_lock if self.access_lock is not None else nullcontext():
            return self.store.list_config()

    def delete(self, key: str) -> bool:
        with self.access_lock if self.access_lock is not None else nullcontext():
            self._validate_key(key)
            if self.mutation_commit is None:
                return self.store.delete_config(key)
            return self.mutation_commit(
                ("delete_config", key),
                "kernel.config.deleted",
                {"key": key},
            )
