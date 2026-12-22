"""Opt-in mutual-TLS worker agent for AI CORE ONE remote compute.

A worker executes only locally registered capability handlers. It never accepts
source code, shell commands, package installs, or arbitrary plugin payloads.
"""
from __future__ import annotations

import asyncio
import json
import math
import ssl
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable, Mapping
from uuid import uuid4

from worldcore.ai.compute_protocol import (
    MAX_MESSAGE_BYTES,
    PROTOCOL_VERSION,
    ProtocolError,
    sign_message,
    verify_message,
)


class WorkerAgentError(RuntimeError):
    """Remote worker agent configuration or execution error."""


class ComputeWorkerAgent:
    """Serve authenticated task requests over caller-configured mutual TLS."""

    def __init__(
        self,
        *,
        node_id: str,
        node_secret: bytes,
        max_workers: int = 2,
        max_pending: int = 8,
    ) -> None:
        if not isinstance(node_id, str) or not node_id.strip() or len(node_id) > 128:
            raise ValueError("node_id must be a non-empty string of at most 128 characters")
        if not isinstance(node_secret, bytes) or len(node_secret) < 32:
            raise ValueError("node_secret must contain at least 32 bytes")
        if isinstance(max_workers, bool) or not isinstance(max_workers, int) or max_workers < 1:
            raise ValueError("max_workers must be a positive integer")
        if (isinstance(max_pending, bool) or not isinstance(max_pending, int)
                or max_pending < max_workers):
            raise ValueError("max_pending must be an integer >= max_workers")
        self.node_id = node_id
        self._secret = node_secret
        self.max_workers = max_workers
        self.max_pending = max_pending
        self._handlers: dict[str, Callable[[Mapping[str, Any]], Any]] = {}
        self._executor = ThreadPoolExecutor(
            max_workers=max_workers, thread_name_prefix="ai-core-remote-worker"
        )
        self._capacity = asyncio.Semaphore(max_pending)
        self._seen_nonces: set[str] = set()
        self._nonce_order: deque[str] = deque()
        self._server: asyncio.AbstractServer | None = None
        self._closed = False

    def register_handler(
        self, capability: str, handler: Callable[[Mapping[str, Any]], Any]
    ) -> None:
        if self._closed:
            raise WorkerAgentError("worker agent is closed")
        if not isinstance(capability, str) or not capability.strip() or len(capability) > 128:
            raise ValueError("capability must be a non-empty string of at most 128 characters")
        if not callable(handler):
            raise TypeError("handler must be callable")
        if capability in self._handlers:
            raise ValueError(f"handler already registered: {capability}")
        self._handlers[capability] = handler

    async def start(
        self, host: str, port: int, *, ssl_context: ssl.SSLContext
    ) -> asyncio.AbstractServer:
        """Start the worker; server TLS must require and validate client certificates."""
        if self._closed:
            raise WorkerAgentError("worker agent is closed")
        if not isinstance(host, str) or not host.strip():
            raise ValueError("host must be a non-empty string")
        if isinstance(port, bool) or not isinstance(port, int) or not 0 <= port <= 65535:
            raise ValueError("port must be between 0 and 65535")
        if not isinstance(ssl_context, ssl.SSLContext):
            raise TypeError("ssl_context must be an SSLContext")
        if ssl_context.verify_mode != ssl.CERT_REQUIRED:
            raise WorkerAgentError("mutual TLS required: server verify_mode must be CERT_REQUIRED")
        if self._server is not None:
            raise WorkerAgentError("worker agent is already listening")
        self._server = await asyncio.start_server(
            self._handle_client, host, port, ssl=ssl_context, limit=MAX_MESSAGE_BYTES
        )
        return self._server

    async def _handle_client(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        task_id = "unknown"
        try:
            raw = await asyncio.wait_for(reader.readline(), timeout=15)
            if not raw or len(raw) > MAX_MESSAGE_BYTES or not raw.endswith(b"\n"):
                raise ProtocolError("invalid or oversized request frame")
            message = json.loads(raw.decode("utf-8"))
            data = verify_message(message, self._secret, expected_node_id=self.node_id)
            nonce = data["nonce"]
            if nonce in self._seen_nonces:
                raise ProtocolError("replayed request")
            self._remember_nonce(nonce)
            if data.get("type") == "heartbeat":
                response = {
                    "version": PROTOCOL_VERSION,
                    "type": "heartbeat",
                    "node_id": self.node_id,
                    "timestamp": time.time(),
                    "nonce": uuid4().hex,
                    "capabilities": sorted(self._handlers),
                    "max_workers": self.max_workers,
                    "max_pending": self.max_pending,
                }
            elif data.get("type") == "task":
                task_id = data.get("task_id")
                capability = data.get("capability")
                payload = data.get("payload")
                if not isinstance(task_id, str) or not task_id or len(task_id) > 128:
                    raise ProtocolError("invalid task identifier")
                if not isinstance(capability, str) or capability not in self._handlers:
                    raise ProtocolError("task capability is not registered")
                if not isinstance(payload, dict):
                    raise ProtocolError("task payload must be a JSON object")
                if self._capacity.locked():
                    raise ProtocolError("worker capacity reached")
                async with self._capacity:
                    loop = asyncio.get_running_loop()
                    result = await loop.run_in_executor(
                        self._executor, self._handlers[capability], payload
                    )
                response = {
                    "version": PROTOCOL_VERSION,
                    "type": "result",
                    "node_id": self.node_id,
                    "task_id": task_id,
                    "timestamp": time.time(),
                    "nonce": uuid4().hex,
                    "result": result,
                }
            else:
                raise ProtocolError("worker accepts task and heartbeat messages only")
            signed = sign_message(response, self._secret)
        except asyncio.CancelledError:
            writer.close()
            raise
        except Exception:
            # Do not leak handler exceptions, paths, or internal details to peers.
            signed = sign_message(
                {
                    "version": PROTOCOL_VERSION,
                    "type": "error",
                    "node_id": self.node_id,
                    "task_id": task_id,
                    "timestamp": time.time(),
                    "nonce": uuid4().hex,
                    "error": "request_rejected_or_execution_failed",
                },
                self._secret,
            )
        try:
            writer.write(json.dumps(signed, separators=(",", ":"), ensure_ascii=False).encode("utf-8") + b"\n")
            await writer.drain()
        except (ConnectionError, asyncio.CancelledError):
            pass
        finally:
            writer.close()
            try:
                await writer.wait_closed()
            except (ConnectionError, asyncio.CancelledError):
                pass

    def _remember_nonce(self, nonce: str) -> None:
        self._seen_nonces.add(nonce)
        self._nonce_order.append(nonce)
        while len(self._nonce_order) > 100_000:
            expired = self._nonce_order.popleft()
            self._seen_nonces.discard(expired)

    async def close(self, *, wait: bool = True) -> None:
        if self._closed:
            return
        self._closed = True
        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()
            self._server = None
        self._executor.shutdown(wait=wait, cancel_futures=True)



def build_client_ssl_context(
    ca_file: str, cert_file: str, key_file: str
) -> ssl.SSLContext:
    """Create a client TLS context that verifies the worker and presents a client cert."""
    context = ssl.create_default_context(ssl.Purpose.SERVER_AUTH, cafile=ca_file)
    context.load_cert_chain(certfile=cert_file, keyfile=key_file)
    context.verify_mode = ssl.CERT_REQUIRED
    context.check_hostname = True
    return context


class RemoteWorkerClient:
    """Send one task to a known worker using a mutual-TLS client context."""

    def __init__(
        self,
        *,
        node_id: str,
        node_secret: bytes,
        ssl_context: ssl.SSLContext,
        server_hostname: str,
        timeout: float = 30.0,
    ) -> None:
        if not isinstance(node_id, str) or not node_id.strip() or len(node_id) > 128:
            raise ValueError("node_id must be a non-empty string of at most 128 characters")
        if not isinstance(node_secret, bytes) or len(node_secret) < 32:
            raise ValueError("node_secret must contain at least 32 bytes")
        if not isinstance(ssl_context, ssl.SSLContext):
            raise TypeError("ssl_context must be an SSLContext")
        if ssl_context.verify_mode != ssl.CERT_REQUIRED or not ssl_context.check_hostname:
            raise WorkerAgentError("client TLS must verify certificates and hostnames")
        if not isinstance(server_hostname, str) or not server_hostname.strip():
            raise ValueError("server_hostname is required for certificate validation")
        if (
            isinstance(timeout, bool)
            or not isinstance(timeout, (int, float))
            or not math.isfinite(timeout)
            or timeout <= 0
        ):
            raise ValueError("timeout must be a finite positive number")
        self.node_id = node_id
        self._secret = node_secret
        self._ssl_context = ssl_context
        self._server_hostname = server_hostname
        self._timeout = timeout

    async def probe(self, host: str, port: int) -> dict[str, Any]:
        """Verify a live worker and return its bounded capability/resource advert."""
        if not isinstance(host, str) or not host.strip():
            raise ValueError("host must be a non-empty string")
        if isinstance(port, bool) or not isinstance(port, int) or not 1 <= port <= 65535:
            raise ValueError("port must be between 1 and 65535")
        request = sign_message(
            {
                "version": PROTOCOL_VERSION,
                "type": "heartbeat",
                "node_id": self.node_id,
                "timestamp": time.time(),
                "nonce": uuid4().hex,
            },
            self._secret,
        )
        reader, writer = await asyncio.wait_for(
            asyncio.open_connection(
                host, port, ssl=self._ssl_context,
                server_hostname=self._server_hostname, limit=MAX_MESSAGE_BYTES,
            ),
            timeout=self._timeout,
        )
        try:
            writer.write(
                json.dumps(request, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
                + b"\\n"
            )
            await asyncio.wait_for(writer.drain(), timeout=self._timeout)
            raw = await asyncio.wait_for(reader.readline(), timeout=self._timeout)
            if not raw or len(raw) > MAX_MESSAGE_BYTES or not raw.endswith(b"\\n"):
                raise WorkerAgentError("invalid heartbeat response frame")
            response = verify_message(
                json.loads(raw.decode("utf-8")), self._secret,
                expected_node_id=self.node_id,
            )
            if response.get("type") != "heartbeat":
                raise WorkerAgentError("unexpected worker heartbeat response")
            capabilities = response.get("capabilities")
            workers = response.get("max_workers")
            pending = response.get("max_pending")
            if (
                not isinstance(capabilities, list)
                or any(not isinstance(item, str) for item in capabilities)
                or isinstance(workers, bool) or not isinstance(workers, int) or workers < 1
                or isinstance(pending, bool) or not isinstance(pending, int)
                or pending < workers
            ):
                raise WorkerAgentError("invalid worker capability or capacity advert")
            return {
                "node_id": self.node_id,
                "capabilities": capabilities,
                "max_workers": workers,
                "max_pending": pending,
                "reachable": True,
            }
        finally:
            writer.close()
            try:
                await writer.wait_closed()
            except ConnectionError:
                pass

    async def execute(
        self, host: str, port: int, capability: str, payload: Mapping[str, Any]
    ) -> Any:
        if not isinstance(host, str) or not host.strip():
            raise ValueError("host must be a non-empty string")
        if isinstance(port, bool) or not isinstance(port, int) or not 1 <= port <= 65535:
            raise ValueError("port must be between 1 and 65535")
        if not isinstance(capability, str) or not capability.strip() or len(capability) > 128:
            raise ValueError("capability must be a non-empty string of at most 128 characters")
        if not isinstance(payload, Mapping):
            raise TypeError("payload must be a mapping")
        task_id = uuid4().hex
        request = sign_message(
            {
                "version": PROTOCOL_VERSION,
                "type": "task",
                "node_id": self.node_id,
                "task_id": task_id,
                "capability": capability,
                "payload": dict(payload),
                "timestamp": time.time(),
                "nonce": uuid4().hex,
            },
            self._secret,
        )
        reader, writer = await asyncio.wait_for(
            asyncio.open_connection(
                host, port, ssl=self._ssl_context,
                server_hostname=self._server_hostname, limit=MAX_MESSAGE_BYTES,
            ),
            timeout=self._timeout,
        )
        try:
            writer.write(json.dumps(request, separators=(",", ":"), ensure_ascii=False).encode("utf-8") + b"\n")
            await asyncio.wait_for(writer.drain(), timeout=self._timeout)
            raw = await asyncio.wait_for(reader.readline(), timeout=self._timeout)
            if not raw or len(raw) > MAX_MESSAGE_BYTES or not raw.endswith(b"\n"):
                raise WorkerAgentError("invalid response frame")
            response = verify_message(
                json.loads(raw.decode("utf-8")), self._secret, expected_node_id=self.node_id
            )
            if response.get("task_id") != task_id:
                raise WorkerAgentError("worker response task identity mismatch")
            if response.get("type") == "error":
                raise WorkerAgentError("remote worker rejected task or execution failed")
            if response.get("type") != "result":
                raise WorkerAgentError("unexpected worker response type")
            return response.get("result")
        finally:
            writer.close()
            try:
                await writer.wait_closed()
            except ConnectionError:
                pass
