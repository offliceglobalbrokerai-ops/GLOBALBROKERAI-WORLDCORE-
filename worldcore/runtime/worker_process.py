"""Spawn-based worker process transport for WORLDCORE.

The worker currently exposes only health and shutdown RPC methods. It does not
load plugin packages or execute third-party module code. A separate process is
a lifecycle boundary, not a security sandbox; OS-level restrictions are still
required before running untrusted code.
"""

from __future__ import annotations

import multiprocessing
import threading
from multiprocessing.connection import Connection
from typing import Any


def _worker_main(connection: Connection) -> None:
    """Serve the deliberately small worker control protocol."""
    try:
        while True:
            try:
                request = connection.recv()
            except EOFError:
                break
            if not isinstance(request, dict):
                connection.send({"ok": False, "error": "invalid_request"})
                continue

            method = request.get("method")
            request_id = request.get("id")
            if method == "health":
                connection.send(
                    {"id": request_id, "ok": True, "result": {"status": "ready"}}
                )
            elif method == "shutdown":
                connection.send({"id": request_id, "ok": True, "result": None})
                break
            else:
                connection.send(
                    {"id": request_id, "ok": False, "error": "method_not_allowed"}
                )
    finally:
        connection.close()


class WorkerProcessError(RuntimeError):
    """Raised when the worker process cannot complete an RPC operation."""


class WorkerProcess:
    """Manage a dedicated spawned process using a bounded request/response API.

    This first iteration is a transport and lifecycle foundation only. It
    intentionally does not import plugin modules or expose an execute RPC.
    """

    def __init__(self, *, request_timeout: float = 2.0) -> None:
        if request_timeout <= 0:
            raise ValueError("request_timeout must be positive")
        self._request_timeout = request_timeout
        self._context = multiprocessing.get_context("spawn")
        self._process: multiprocessing.Process | None = None
        self._connection: Connection | None = None
        self._lock = threading.RLock()
        self._next_request_id = 1

    def start(self) -> None:
        """Create the worker process and verify its health response."""
        with self._lock:
            if self.is_alive():
                return
            # A crashed child may leave a stale Process handle and pipe behind.
            # Dispose of those resources before replacing the process object.
            self._discard_stopped_process()
            parent, child = self._context.Pipe(duplex=True)
            process = self._context.Process(
                target=_worker_main,
                args=(child,),
                name="worldcore-worker",
                daemon=True,
            )
            process.start()
            child.close()
            self._process = process
            self._connection = parent
            try:
                self._request("health")
            except Exception:
                self._terminate()
                raise

    def health(self) -> dict[str, str]:
        """Return the worker health payload."""
        result = self._request("health")
        if not isinstance(result, dict) or result.get("status") != "ready":
            raise WorkerProcessError("worker returned an invalid health response")
        return result

    def shutdown(self, *, grace_period: float = 2.0) -> None:
        """Request graceful shutdown, then terminate/kill if it does not exit."""
        if grace_period < 0:
            raise ValueError("grace_period cannot be negative")
        with self._lock:
            process = self._process
            if process is None:
                return
            if process.is_alive():
                try:
                    self._request("shutdown")
                except WorkerProcessError:
                    pass
                process.join(grace_period)
                if process.is_alive():
                    process.terminate()
                    process.join(grace_period)
                if process.is_alive() and hasattr(process, "kill"):
                    process.kill()
                    process.join(grace_period)
            self._close_connection()
            if not process.is_alive():
                process.close()
            self._process = None

    def is_alive(self) -> bool:
        """Return whether the managed child process is alive."""
        return self._process is not None and self._process.is_alive()

    @property
    def pid(self) -> int | None:
        """Return the worker PID when the process has started."""
        return None if self._process is None else self._process.pid

    def _request(self, method: str) -> Any:
        with self._lock:
            process = self._process
            connection = self._connection
            if process is None or connection is None or not process.is_alive():
                raise WorkerProcessError("worker process is not running")
            request_id = self._next_request_id
            self._next_request_id += 1
            try:
                connection.send({"id": request_id, "method": method})
                if not connection.poll(self._request_timeout):
                    raise WorkerProcessError(f"worker RPC timed out: {method}")
                response = connection.recv()
            except (EOFError, OSError) as error:
                raise WorkerProcessError("worker communication failed") from error
            if not isinstance(response, dict) or response.get("id") != request_id:
                raise WorkerProcessError("worker returned a malformed response")
            if response.get("ok") is not True:
                raise WorkerProcessError(
                    str(response.get("error", "worker request failed"))
                )
            return response.get("result")

    def _discard_stopped_process(self) -> None:
        process = self._process
        if process is not None and not process.is_alive():
            self._close_connection()
            process.close()
            self._process = None

    def _terminate(self) -> None:
        process = self._process
        if process is not None and process.is_alive():
            process.terminate()
            process.join(1.0)
            if process.is_alive() and hasattr(process, "kill"):
                process.kill()
                process.join(1.0)
        self._close_connection()
        if process is not None and not process.is_alive():
            process.close()
        self._process = None

    def _close_connection(self) -> None:
        if self._connection is not None:
            self._connection.close()
            self._connection = None
