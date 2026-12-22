"""Authenticated, bounded Unix-domain IPC for isolated OMEGA workers.

This module exposes read-only worker operations only. It does not execute agent
code or replace OS sandboxing; deploy workers under a separate OS identity and
a platform sandbox before treating process separation as a security boundary.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import socket
import socketserver
import sqlite3
from contextlib import closing
import stat
import secrets
import tempfile
import threading
import time
from collections import OrderedDict
from pathlib import Path
from typing import Any

_MAX_FRAME = 8192
_MAX_CLOCK_SKEW_SECONDS = 30
_MAX_NONCES_PER_AGENT = 4096
_ALLOWED_OPERATIONS = frozenset({"heartbeat", "task_status"})
_UNIX_PATH_MAX = 107  # Linux sockaddr_un.sun_path includes a terminating NUL.


class IPCError(ValueError):
    """Raised when an OMEGA worker IPC request is invalid or unauthorized."""


def _canonical(payload: dict[str, Any]) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")


def _read_frame(connection: socket.socket) -> bytes:
    chunks = bytearray()
    while len(chunks) <= _MAX_FRAME:
        chunk = connection.recv(min(1024, _MAX_FRAME + 1 - len(chunks)))
        if not chunk:
            break
        newline = chunk.find(b"\n")
        if newline >= 0:
            chunks.extend(chunk[:newline])
            if len(chunks) > _MAX_FRAME:
                raise IPCError("IPC frame exceeds size limit")
            return bytes(chunks)
        chunks.extend(chunk)
    raise IPCError("incomplete or oversized IPC frame")


class _IPCRequestHandler(socketserver.BaseRequestHandler):
    def handle(self) -> None:
        self.request.settimeout(3.0)
        try:
            raw = _read_frame(self.request)
            payload = json.loads(raw.decode("ascii"))
            result = self.server.owner._handle(payload)  # type: ignore[attr-defined]
            response = {"ok": True, "result": result}
        except Exception as exc:
            response = {"ok": False, "error": type(exc).__name__}
        encoded = _canonical(response) + b"\n"
        if len(encoded) <= _MAX_FRAME:
            self.request.sendall(encoded)


class _ThreadedUnixServer(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True
    allow_reuse_address = False


class _PersistentNonceStore:
    """Atomic SQLite replay protection that survives IPC server restarts."""

    def __init__(self, database: str | Path) -> None:
        requested = Path(database).expanduser()
        if requested.is_symlink():
            raise ValueError("IPC nonce database must not be a symlink")
        self.path = requested.resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        parent = self.path.parent.stat()
        if parent.st_uid != os.getuid() or stat.S_IMODE(parent.st_mode) & 0o077:
            raise PermissionError("IPC nonce directory must be owned by this user and mode 0700")
        with closing(self._connect()) as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS ipc_nonces (
                    agent_id TEXT NOT NULL,
                    nonce TEXT NOT NULL,
                    seen_at REAL NOT NULL,
                    PRIMARY KEY(agent_id, nonce)
                )
            """)
        file_stat = self.path.stat()
        if file_stat.st_uid != os.getuid():
            raise PermissionError("IPC nonce database must be owned by this user")
        os.chmod(self.path, 0o600)

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=10, isolation_level=None)
        connection.execute("PRAGMA busy_timeout=10000")
        connection.execute("PRAGMA synchronous=FULL")
        return connection

    def consume(self, agent_id: str, nonce: str) -> bool:
        now = time.time()
        with closing(self._connect()) as connection:
            connection.execute("BEGIN IMMEDIATE")
            try:
                connection.execute("DELETE FROM ipc_nonces WHERE seen_at < ?", (now - 60.0,))
                connection.execute(
                    "INSERT INTO ipc_nonces(agent_id, nonce, seen_at) VALUES (?, ?, ?)",
                    (agent_id, nonce, now),
                )
                connection.execute(
                    "DELETE FROM ipc_nonces WHERE agent_id=? AND nonce NOT IN "
                    "(SELECT nonce FROM ipc_nonces WHERE agent_id=? ORDER BY seen_at DESC LIMIT ?)",
                    (agent_id, agent_id, _MAX_NONCES_PER_AGENT),
                )
                connection.execute("COMMIT")
                return True
            except sqlite3.IntegrityError:
                connection.execute("ROLLBACK")
                return False
            except Exception:
                connection.execute("ROLLBACK")
                raise


class AgentIPCServer:
    """Expose only heartbeat and task-status reads to individually credentialed agents."""

    def __init__(
        self, socket_path: str | Path, director: Any, credentials: dict[str, bytes],
        *, nonce_database: str | Path | None = None,
    ) -> None:
        if not hasattr(socket, "AF_UNIX"):
            raise OSError("Unix-domain sockets are not supported on this platform")
        if not credentials:
            raise ValueError("at least one agent IPC credential is required")
        if any(not isinstance(key, str) or not key.strip() for key in credentials):
            raise ValueError("agent credential identities must be nonblank")
        if any(not isinstance(value, bytes) or len(value) < 32 for value in credentials.values()):
            raise ValueError("each agent IPC credential must contain at least 32 random bytes")
        requested_path = Path(socket_path)
        if len(os.fsencode(requested_path)) >= _UNIX_PATH_MAX:
            # Android/Termux and pytest temp roots can exceed sun_path. Use a
            # random short socket name in the system temp directory instead.
            temp_dir = Path(tempfile.gettempdir())
            temp_mode = stat.S_IMODE(temp_dir.stat().st_mode)
            temp_sticky = bool(temp_dir.stat().st_mode & stat.S_ISVTX)
            if temp_mode & 0o007 and not temp_sticky:
                raise PermissionError("fallback IPC directory must be private or sticky")
            self.socket_path = temp_dir / ("omega-" + secrets.token_hex(12) + ".sock")
        else:
            self.socket_path = requested_path
        self.director = director
        self._credentials = dict(credentials)
        self._nonces: dict[str, OrderedDict[str, float]] = {}\n        self._nonce_store = None if nonce_database is None else _PersistentNonceStore(nonce_database)
        self._lock = threading.RLock()
        self._server: _ThreadedUnixServer | None = None
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._server is not None:
            raise RuntimeError("IPC server is already running")
        self.socket_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        parent_stat = self.socket_path.parent.stat()
        parent_mode = stat.S_IMODE(parent_stat.st_mode)
        parent_is_sticky = bool(parent_stat.st_mode & stat.S_ISVTX)
        if parent_mode & 0o077 and not parent_is_sticky:
            raise PermissionError("IPC socket directory must be private or a sticky system temp directory")
        if self.socket_path.exists():
            raise FileExistsError("IPC socket path already exists; refusing to replace it")
        server = _ThreadedUnixServer(str(self.socket_path), _IPCRequestHandler)
        server.owner = self  # type: ignore[attr-defined]
        os.chmod(self.socket_path, 0o600)
        self._server = server
        self._thread = threading.Thread(target=server.serve_forever, name="omega-agent-ipc", daemon=True)
        self._thread.start()

    def set_credential(self, agent_id: str, credential: bytes) -> None:
        """Replace one live worker key after OMEGA performs credential rotation."""
        if not isinstance(agent_id, str) or not agent_id.strip():
            raise ValueError("agent identity must be nonblank")
        if not isinstance(credential, bytes) or len(credential) < 32:
            raise ValueError("agent IPC credential must contain at least 32 random bytes")
        with self._lock:
            self._credentials[agent_id] = bytes(credential)
            self._nonces.pop(agent_id, None)

    def revoke_agent(self, agent_id: str) -> None:
        """Immediately invalidate an agent key and its replay cache."""
        with self._lock:
            self._credentials.pop(agent_id, None)
            self._nonces.pop(agent_id, None)

    def close(self) -> None:
        server, thread = self._server, self._thread
        self._server = None
        self._thread = None
        if server is not None:
            server.shutdown()
            server.server_close()
        if thread is not None:
            thread.join(timeout=5)
        try:
            self.socket_path.unlink()
        except FileNotFoundError:
            pass

    def _handle(self, payload: Any) -> dict[str, Any]:
        if not isinstance(payload, dict) or set(payload) != {
            "agent_id", "operation", "task_id", "nonce", "timestamp", "mac"
        }:
            raise IPCError("invalid IPC request schema")
        agent_id = payload["agent_id"]
        operation = payload["operation"]
        task_id = payload["task_id"]
        nonce = payload["nonce"]
        timestamp = payload["timestamp"]
        mac = payload["mac"]
        if not isinstance(agent_id, str):
            raise IPCError("unknown agent")
        if operation not in _ALLOWED_OPERATIONS:
            raise IPCError("operation is not exposed over worker IPC")
        if operation == "task_status" and (not isinstance(task_id, str) or not task_id.strip()):
            raise IPCError("task_status requires a task id")
        if operation == "heartbeat" and task_id is not None:
            raise IPCError("heartbeat does not accept a task id")
        if not isinstance(nonce, str) or len(nonce) != 32:
            raise IPCError("invalid request nonce")
        if not isinstance(timestamp, int) or abs(time.time() - timestamp) > _MAX_CLOCK_SKEW_SECONDS:
            raise IPCError("request timestamp is outside the allowed window")
        if not isinstance(mac, str) or len(mac) != 64:
            raise IPCError("invalid request authenticator")
        unsigned = {key: value for key, value in payload.items() if key != "mac"}
        with self._lock:
            credential = self._credentials.get(agent_id)
            if credential is None:
                raise IPCError("unknown agent")
            expected = hmac.new(credential, _canonical(unsigned), hashlib.sha256).hexdigest()
            if not hmac.compare_digest(mac, expected):
                raise IPCError("request authentication failed")
            if self._nonce_store is not None:
                if not self._nonce_store.consume(agent_id, nonce):
                    raise IPCError("request nonce replay detected")
            else:
                seen = self._nonces.setdefault(agent_id, OrderedDict())
                if nonce in seen:
                    raise IPCError("request nonce replay detected")
                seen[nonce] = time.time()
                while len(seen) > _MAX_NONCES_PER_AGENT:
                    seen.popitem(last=False)

        profiles = {profile.agent_id: profile for profile in self.director.list_agents()}
        profile = profiles.get(agent_id)
        if profile is None or not profile.enabled:
            raise IPCError("agent is unknown or disabled")
        if operation == "heartbeat":
            return {"agent_id": agent_id, "accepted": True, "authority": self.director.status.identity}
        delegation = self.director.get_task(task_id)
        if delegation.agent_id != agent_id:
            raise IPCError("task is not assigned to this agent")
        return {
            "task_id": delegation.task_id,
            "state": delegation.state,
            "purpose": delegation.purpose,
            "expires_at": delegation.capability.expires_at.isoformat(),
        }


def worker_ipc_request(
    socket_path: str | Path,
    credential: bytes,
    agent_id: str,
    operation: str,
    task_id: str | None = None,
    *,
    timeout: float = 3.0,
) -> dict[str, Any]:
    """Send one authenticated worker request; credentials are per-agent and never shared."""
    if len(credential) < 32:
        raise ValueError("worker IPC credential must contain at least 32 random bytes")
    if operation not in _ALLOWED_OPERATIONS:
        raise IPCError("operation is not exposed over worker IPC")
    payload: dict[str, Any] = {
        "agent_id": agent_id,
        "operation": operation,
        "task_id": task_id,
        "nonce": os.urandom(16).hex(),
        "timestamp": int(time.time()),
    }
    payload["mac"] = hmac.new(credential, _canonical(payload), hashlib.sha256).hexdigest()
    connection = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    connection.settimeout(timeout)
    try:
        connection.connect(str(socket_path))
        connection.sendall(_canonical(payload) + b"\n")
        response = json.loads(_read_frame(connection).decode("ascii"))
    finally:
        connection.close()
    if not isinstance(response, dict) or response.get("ok") is not True:
        raise IPCError("OMEGA rejected worker IPC request")
    result = response.get("result")
    if not isinstance(result, dict):
        raise IPCError("OMEGA returned an invalid IPC response")
    return result
