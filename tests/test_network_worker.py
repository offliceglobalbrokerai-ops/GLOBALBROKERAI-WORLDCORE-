import asyncio
import json
import ssl
import time

import pytest

from worldcore.ai.compute_protocol import sign_message, verify_message
from worldcore.ai.network_worker import ComputeWorkerAgent, RemoteWorkerClient, WorkerAgentError


SECRET = b"worker-agent-test-secret-material-32-bytes"


def test_worker_requires_registered_trusted_handler():
    agent = ComputeWorkerAgent(node_id="worker-1", node_secret=SECRET)
    agent.register_handler("sum", lambda payload: payload["a"] + payload["b"])
    with pytest.raises(ValueError, match="already registered"):
        agent.register_handler("sum", lambda payload: 0)
    asyncio.run(agent.close())


def test_worker_requires_mutual_tls_server_context():
    agent = ComputeWorkerAgent(node_id="worker-1", node_secret=SECRET)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    with pytest.raises(WorkerAgentError, match="mutual TLS"):
        asyncio.run(agent.start("127.0.0.1", 0, ssl_context=context))
    asyncio.run(agent.close())


def test_remote_client_requires_hostname_verification():
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    with pytest.raises(WorkerAgentError, match="verify certificates"):
        RemoteWorkerClient(
            node_id="worker-1", node_secret=SECRET, ssl_context=context,
            server_hostname="localhost",
        )


def test_remote_worker_error_response_keeps_original_task_id():
    agent = ComputeWorkerAgent(node_id="worker-1", node_secret=SECRET)
    message = sign_message(
        {
            "version": 1,
            "type": "task",
            "node_id": "worker-1",
            "task_id": "task-preserve-id",
            "capability": "not-registered",
            "payload": {},
            "timestamp": time.time(),
            "nonce": "request-nonce-012345",
        },
        SECRET,
    )

    class FakeWriter:
        def __init__(self):
            self.data = b""
            self.closed = False

        def write(self, data):
            self.data += data

        async def drain(self):
            return None

        def close(self):
            self.closed = True

        async def wait_closed(self):
            return None

    async def run():
        reader = asyncio.StreamReader()
        reader.feed_data(json.dumps(message).encode() + b"\n")
        reader.feed_eof()
        writer = FakeWriter()
        await agent._handle_client(reader, writer)
        assert writer.closed
        response = verify_message(json.loads(writer.data), SECRET, expected_node_id="worker-1")
        assert response["type"] == "error"
        assert response["task_id"] == "task-preserve-id"
        await agent.close()

    asyncio.run(run())


def test_remote_client_rejects_non_finite_timeout():
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname = True
    context.verify_mode = ssl.CERT_REQUIRED
    with pytest.raises(ValueError, match="finite positive"):
        RemoteWorkerClient(
            node_id="worker-1", node_secret=SECRET, ssl_context=context,
            server_hostname="localhost", timeout=float("nan"),
        )


def test_worker_heartbeat_reports_live_capabilities_and_capacity():
    agent = ComputeWorkerAgent(
        node_id="worker-heartbeat", node_secret=SECRET, max_workers=2, max_pending=5
    )
    agent.register_handler("sha256", lambda payload: payload)
    message = sign_message(
        {
            "version": 1,
            "type": "heartbeat",
            "node_id": "worker-heartbeat",
            "timestamp": time.time(),
            "nonce": "heartbeat-nonce-012345",
        },
        SECRET,
    )

    class FakeWriter:
        def __init__(self):
            self.data = b""
            self.closed = False

        def write(self, data):
            self.data += data

        async def drain(self):
            return None

        def close(self):
            self.closed = True

        async def wait_closed(self):
            return None

    async def run():
        reader = asyncio.StreamReader()
        reader.feed_data(json.dumps(message).encode() + b"\n")
        reader.feed_eof()
        writer = FakeWriter()
        await agent._handle_client(reader, writer)
        response = verify_message(
            json.loads(writer.data), SECRET, expected_node_id="worker-heartbeat"
        )
        assert writer.closed
        assert response["type"] == "heartbeat"
        assert response["capabilities"] == ["sha256"]
        assert response["max_workers"] == 2
        assert response["max_pending"] == 5
        await agent.close()

    asyncio.run(run())


def test_remote_client_probe_validates_authenticated_worker_advert(monkeypatch):
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname = True
    context.verify_mode = ssl.CERT_REQUIRED
    client = RemoteWorkerClient(
        node_id="worker-probe", node_secret=SECRET, ssl_context=context,
        server_hostname="worker-probe.local",
    )
    response = sign_message(
        {
            "version": 1,
            "type": "heartbeat",
            "node_id": "worker-probe",
            "timestamp": time.time(),
            "nonce": "heartbeat-response-012345",
            "capabilities": ["batch_sha256", "sha256"],
            "max_workers": 2,
            "max_pending": 4,
        },
        SECRET,
    )

    class FakeWriter:
        def __init__(self):
            self.data = b""
            self.closed = False

        def write(self, data):
            self.data += data

        async def drain(self):
            return None

        def close(self):
            self.closed = True

        async def wait_closed(self):
            return None

    writer = FakeWriter()

    async def fake_open_connection(*args, **kwargs):
        reader = asyncio.StreamReader()
        reader.feed_data(json.dumps(response).encode() + b"\\n")
        reader.feed_eof()
        return reader, writer

    monkeypatch.setattr(
        "worldcore.ai.network_worker.asyncio.open_connection", fake_open_connection
    )
    result = asyncio.run(client.probe("192.0.2.10", 9443))
    assert result == {
        "node_id": "worker-probe",
        "capabilities": ["batch_sha256", "sha256"],
        "max_workers": 2,
        "max_pending": 4,
        "reachable": True,
    }
    request = verify_message(json.loads(writer.data), SECRET)
    assert request["type"] == "heartbeat"
    assert writer.closed
