"""Lifecycle registry for explicitly paired remote compute workers.

The registry records authenticated probe results; enrollment alone never implies
that a worker is online. It does not persist secrets, discover arbitrary hosts,
or execute remote work.
"""
from __future__ import annotations

import math
import time
from dataclasses import dataclass
from typing import Any, Callable


class RemoteWorkerRegistryError(RuntimeError):
    """Invalid or inconsistent remote worker lifecycle operation."""


@dataclass(frozen=True)
class RemoteWorkerStatus:
    node_id: str
    host: str
    port: int
    state: str
    capabilities: tuple[str, ...]
    max_workers: int
    max_pending: int
    last_seen: float | None
    consecutive_failures: int
    last_error: str | None


class RemoteWorkerRegistry:
    """Track only explicitly configured workers and their authenticated liveness."""

    def __init__(
        self,
        *,
        stale_after: float = 30.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if (
            isinstance(stale_after, bool)
            or not isinstance(stale_after, (int, float))
            or not math.isfinite(stale_after)
            or stale_after <= 0
        ):
            raise ValueError("stale_after must be a finite positive number")
        if not callable(clock):
            raise TypeError("clock must be callable")
        self.stale_after = float(stale_after)
        self._clock = clock
        self._workers: dict[str, dict[str, Any]] = {}

    @staticmethod
    def _validate_endpoint(node_id: str, host: str, port: int, client: Any) -> None:
        if not isinstance(node_id, str) or not node_id.strip() or len(node_id) > 128:
            raise ValueError("node_id must be a non-empty string of at most 128 characters")
        if not isinstance(host, str) or not host.strip() or len(host) > 255:
            raise ValueError("host must be a non-empty string of at most 255 characters")
        if isinstance(port, bool) or not isinstance(port, int) or not 1 <= port <= 65535:
            raise ValueError("port must be between 1 and 65535")
        if getattr(client, "node_id", None) != node_id:
            raise ValueError("client identity must match node_id")
        if not callable(getattr(client, "probe", None)):
            raise TypeError("client must provide an async probe method")

    @staticmethod
    def _advertisement(node_id: str, result: Any) -> tuple[tuple[str, ...], int, int]:
        if not isinstance(result, dict) or result.get("node_id") != node_id:
            raise RemoteWorkerRegistryError("authenticated worker identity mismatch")
        if result.get("reachable") is not True:
            raise RemoteWorkerRegistryError("worker did not confirm reachability")
        capabilities = result.get("capabilities")
        workers = result.get("max_workers")
        pending = result.get("max_pending")
        if (
            not isinstance(capabilities, list)
            or any(\n                not isinstance(item, str) or not item or len(item) > 128\n                for item in capabilities\n            )
            or len(set(capabilities)) != len(capabilities)
            or isinstance(workers, bool) or not isinstance(workers, int) or workers < 1
            or isinstance(pending, bool) or not isinstance(pending, int) or pending < workers
        ):
            raise RemoteWorkerRegistryError("invalid authenticated worker advertisement")
        return tuple(sorted(capabilities)), workers, pending

    async def enroll(
        self,
        node_id: str,
        client: Any,
        *,
        host: str,
        port: int,
        required_capabilities: tuple[str, ...] | list[str] = (),
    ) -> RemoteWorkerStatus:
        """Enroll after a successful authenticated probe; never trust configuration alone."""
        self._validate_endpoint(node_id, host, port, client)
        if not isinstance(required_capabilities, (tuple, list)) or any(
            not isinstance(item, str) or not item for item in required_capabilities
        ):
            raise ValueError("required_capabilities must contain non-empty strings")
        advertised, workers, pending = self._advertisement(
            node_id, await client.probe(host, port)
        )
        missing = set(required_capabilities).difference(advertised)
        if missing:
            raise RemoteWorkerRegistryError(
                "worker is missing required capabilities: " + ", ".join(sorted(missing))
            )
        now = self._clock()
        self._workers[node_id] = {
            "client": client,
            "host": host,
            "port": port,
            "state": "online",
            "capabilities": advertised,
            "max_workers": workers,
            "max_pending": pending,
            "last_seen": now,
            "consecutive_failures": 0,
            "last_error": None,
        }
        return self.get(node_id)

    async def refresh(self, node_id: str) -> RemoteWorkerStatus:
        """Refresh one worker; failed probes mark it offline without replaying tasks."""
        entry = self._workers.get(node_id)
        if entry is None:
            raise KeyError(node_id)
        try:
            advertised, workers, pending = self._advertisement(
                node_id, await entry["client"].probe(entry["host"], entry["port"])
            )
            if not set(entry["capabilities"]).issubset(advertised):
                raise RemoteWorkerRegistryError("worker capabilities changed after enrollment")
        except Exception as exc:
            entry["consecutive_failures"] += 1
            entry["state"] = "offline"
            entry["last_error"] = type(exc).__name__ + ": " + str(exc)[:240]
            return self.get(node_id)
        entry.update(
            state="online",
            capabilities=advertised,
            max_workers=workers,
            max_pending=pending,
            last_seen=self._clock(),
            consecutive_failures=0,
            last_error=None,
        )
        return self.get(node_id)

    def mark_stale(self) -> tuple[RemoteWorkerStatus, ...]:
        """Mark online records stale when their last authenticated probe has expired."""
        now = self._clock()
        changed = []
        for node_id, entry in self._workers.items():
            if (
                entry["state"] == "online"
                and now - entry["last_seen"] > self.stale_after
            ):
                entry["state"] = "stale"
                changed.append(self.get(node_id))
        return tuple(changed)

    def get(self, node_id: str) -> RemoteWorkerStatus:
        entry = self._workers[node_id]
        return RemoteWorkerStatus(
            node_id=node_id,
            host=entry["host"],
            port=entry["port"],
            state=entry["state"],
            capabilities=entry["capabilities"],
            max_workers=entry["max_workers"],
            max_pending=entry["max_pending"],
            last_seen=entry["last_seen"],
            consecutive_failures=entry["consecutive_failures"],
            last_error=entry["last_error"],
        )

    def list_workers(self) -> tuple[RemoteWorkerStatus, ...]:
        self.mark_stale()
        return tuple(self.get(node_id) for node_id in sorted(self._workers))

    def unregister(self, node_id: str) -> bool:
        """Remove an explicitly enrolled node; does not shut down the remote process."""
        return self._workers.pop(node_id, None) is not None

    def snapshot(self) -> dict[str, Any]:
        workers = self.list_workers()
        return {
            "worker_count": len(workers),
            "online_count": sum(item.state == "online" for item in workers),
            "stale_count": sum(item.state == "stale" for item in workers),
            "offline_count": sum(item.state == "offline" for item in workers),
            "workers": [
                {
                    "node_id": item.node_id,
                    "host": item.host,
                    "port": item.port,
                    "state": item.state,
                    "capabilities": list(item.capabilities),
                    "max_workers": item.max_workers,
                    "max_pending": item.max_pending,
                    "last_seen": item.last_seen,
                    "consecutive_failures": item.consecutive_failures,
                    "last_error": item.last_error,
                }
                for item in workers
            ],
        }
