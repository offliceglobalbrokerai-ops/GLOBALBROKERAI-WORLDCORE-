import asyncio

import pytest

from worldcore.ai.remote_worker_registry import (
    RemoteWorkerRegistry,
    RemoteWorkerRegistryError,
)


class FakeWorkerClient:
    def __init__(self, node_id, advert):
        self.node_id = node_id
        self.advert = advert
        self.error = None
        self.probes = 0

    async def probe(self, host, port):
        self.probes += 1
        if self.error is not None:
            raise self.error
        return dict(self.advert)


def advert(node_id, capabilities=None):
    return {
        "node_id": node_id,
        "capabilities": capabilities or ["sha256"],
        "max_workers": 2,
        "max_pending": 4,
        "reachable": True,
    }


def test_enroll_requires_authenticated_live_probe_and_capabilities():
    registry = RemoteWorkerRegistry()
    client = FakeWorkerClient("tablet-01", advert("tablet-01"))
    status = asyncio.run(
        registry.enroll(
            "tablet-01", client, host="192.0.2.10", port=9443,
            required_capabilities=["sha256"],
        )
    )
    assert status.state == "online"
    assert status.capabilities == ("sha256",)
    assert client.probes == 1

    missing = FakeWorkerClient("tablet-02", advert("tablet-02"))
    with pytest.raises(RemoteWorkerRegistryError, match="missing required"):
        asyncio.run(
            registry.enroll(
                "tablet-02", missing, host="192.0.2.11", port=9443,
                required_capabilities=["batch_sha256"],
            )
        )
    assert registry.snapshot()["worker_count"] == 1


def test_registry_marks_stale_then_recovers_after_authenticated_probe():
    now = [100.0]
    registry = RemoteWorkerRegistry(stale_after=10, clock=lambda: now[0])
    client = FakeWorkerClient("redmi-01", advert("redmi-01"))
    asyncio.run(
        registry.enroll("redmi-01", client, host="192.0.2.12", port=9443)
    )

    now[0] = 111.0
    stale = registry.mark_stale()
    assert len(stale) == 1
    assert stale[0].state == "stale"
    assert registry.snapshot()["stale_count"] == 1

    now[0] = 112.0
    recovered = asyncio.run(registry.refresh("redmi-01"))
    assert recovered.state == "online"
    assert recovered.consecutive_failures == 0
    assert recovered.last_seen == 112.0


def test_failed_refresh_marks_worker_offline_without_claiming_reachability():
    registry = RemoteWorkerRegistry()
    client = FakeWorkerClient("tablet-03", advert("tablet-03"))
    asyncio.run(
        registry.enroll("tablet-03", client, host="192.0.2.13", port=9443)
    )
    client.error = TimeoutError("probe timeout")
    status = asyncio.run(registry.refresh("tablet-03"))
    assert status.state == "offline"
    assert status.consecutive_failures == 1
    assert status.last_error.startswith("TimeoutError:")
    assert registry.snapshot()["offline_count"] == 1


def test_registry_rejects_identity_and_malformed_worker_advertisements():
    registry = RemoteWorkerRegistry()
    wrong_identity = FakeWorkerClient("node-a", advert("node-b"))
    with pytest.raises(RemoteWorkerRegistryError, match="identity mismatch"):
        asyncio.run(
            registry.enroll("node-a", wrong_identity, host="192.0.2.14", port=9443)
        )

    malformed = advert("node-c")
    malformed["max_workers"] = True
    client = FakeWorkerClient("node-c", malformed)
    with pytest.raises(RemoteWorkerRegistryError, match="advertisement"):
        asyncio.run(
            registry.enroll("node-c", client, host="192.0.2.15", port=9443)
        )


def test_unregister_removes_only_the_selected_registry_record():
    registry = RemoteWorkerRegistry()
    client = FakeWorkerClient("node-d", advert("node-d"))
    asyncio.run(registry.enroll("node-d", client, host="192.0.2.16", port=9443))
    assert registry.unregister("node-d") is True
    assert registry.unregister("node-d") is False
    assert registry.snapshot()["worker_count"] == 0
