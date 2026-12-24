"""Tenant-isolated operational configuration for OMNIOGEN Kernel."""
from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from typing import Any

from worldcore.kernel.events import Event


_KEY = re.compile(r"^[a-z][a-z0-9]*(?:[._-][a-z0-9]+)*$")
_TENANT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_FORBIDDEN = (
    "secret", "password", "token", "credential", "private", "api_key", "apikey",
)
_MAX_VALUE_BYTES = 8192
_MAX_ENTRIES = 256


class KernelTenantConfigManager:
    """Persist bounded non-secret settings under an exact tenant namespace."""

    def __init__(self, store: Any, events: Any) -> None:
        self.store = store
        self.events = events

    @staticmethod
    def _validate_tenant(tenant_id: str) -> None:
        if not isinstance(tenant_id, str) or not _TENANT.fullmatch(tenant_id):
            raise ValueError("tenant_id must be a canonical ASCII identifier")

    @staticmethod
    def _validate_key(key: str) -> None:
        if (
            not isinstance(key, str)
            or len(key) > 100
            or not _KEY.fullmatch(key)
            or any(part in key for part in _FORBIDDEN)
        ):
            raise ValueError("tenant configuration key is invalid or secret-like")

    @classmethod
    def _validate_value(cls, value: object) -> None:
        try:
            encoded = json.dumps(
                value, sort_keys=True, separators=(",", ":"), allow_nan=False,
            ).encode("utf-8")
        except (TypeError, ValueError, UnicodeEncodeError, RecursionError) as exc:
            raise ValueError("tenant configuration must be finite JSON data") from exc
        if len(encoded) > _MAX_VALUE_BYTES:
            raise ValueError("tenant configuration value exceeds 8 KiB")

        def inspect(item: object) -> None:
            if isinstance(item, dict):
                for key, child in item.items():
                    lowered = str(key).lower()
                    if any(part in lowered for part in _FORBIDDEN):
                        raise ValueError("secret-like fields are not allowed in tenant config")
                    inspect(child)
            elif isinstance(item, list):
                for child in item:
                    inspect(child)
            elif isinstance(item, str):
                lowered = item.lower()
                if lowered.startswith(("bearer ", "ghp_", "github_pat_", "sk-")):
                    raise ValueError("credential-like values are not allowed in tenant config")

        inspect(value)

    def set(
        self, tenant_id: str, key: str, value: object, *, actor_id: str = "system",
    ) -> dict[str, object]:
        self._validate_tenant(tenant_id)
        self._validate_key(key)
        self._validate_value(value)
        if not isinstance(actor_id, str) or not _TENANT.fullmatch(actor_id):
            raise ValueError("actor_id must be a canonical ASCII identifier")
        now = datetime.now(UTC).isoformat()
        event = Event(
            "kernel.tenant_config.updated",
            {"tenant_id": tenant_id, "key": key},
        )
        inserted = self.store.save_tenant_config_with_event(
            tenant_id, key, value, now,
            event_id=event.event_id, event_name=event.name,
            payload=event.payload, actor_id=actor_id,
        )
        if inserted:
            self.events.publish(event)
        result = self.store.get_tenant_config(tenant_id, key)
        if result is None:
            raise RuntimeError("tenant configuration write could not be read back")
        return result

    def get(self, tenant_id: str, key: str) -> dict[str, object] | None:
        self._validate_tenant(tenant_id)
        self._validate_key(key)
        return self.store.get_tenant_config(tenant_id, key)

    def list(self, tenant_id: str) -> list[dict[str, object]]:
        self._validate_tenant(tenant_id)
        return self.store.list_tenant_config(tenant_id)

    def delete(
        self, tenant_id: str, key: str, *, actor_id: str = "system",
    ) -> bool:
        self._validate_tenant(tenant_id)
        self._validate_key(key)
        if not isinstance(actor_id, str) or not _TENANT.fullmatch(actor_id):
            raise ValueError("actor_id must be a canonical ASCII identifier")
        now = datetime.now(UTC).isoformat()
        event = Event(
            "kernel.tenant_config.deleted",
            {"tenant_id": tenant_id, "key": key},
        )
        deleted, inserted = self.store.delete_tenant_config_with_event(
            tenant_id, key, now, event_id=event.event_id,
            event_name=event.name, payload=event.payload, actor_id=actor_id,
        )
        if inserted:
            self.events.publish(event)
        return deleted
