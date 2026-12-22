import asyncio
import ssl

import pytest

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
