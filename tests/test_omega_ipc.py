from __future__ import annotations

import hashlib
import hmac
import json
import os
import socket
import stat
import time
from pathlib import Path

import pytest

from worldcore.omega import AgentProfile, AuditLog, OmegaDirector, RevocationRegistry
from worldcore.omega.ipc import AgentIPCServer, IPCError, worker_ipc_request


def _setup(tmp_path):
    director = OmegaDirector(
        revocations=RevocationRegistry(tmp_path / "revocations.sqlite3"),
        audit=AuditLog(tmp_path / "audit.jsonl"),
        state_database=tmp_path / "omega.sqlite3",
    )
    director.register_agent(AgentProfile("worker-a", "worker", frozenset({"read"})))
    director.register_agent(AgentProfile("worker-b", "worker", frozenset({"read"})))
    credential_a = os.urandom(32)
    credential_b = os.urandom(32)
    server = AgentIPCServer(
        tmp_path / "private" / "omega.sock",
        director,
        {"worker-a": credential_a, "worker-b": credential_b},
    )
    return director, server, credential_a, credential_b


def test_worker_ipc_authenticates_agent_and_returns_limited_heartbeat(tmp_path):
    _director, server, credential, _other = _setup(tmp_path)
    server.start()
    try:
        result = worker_ipc_request(server.socket_path, credential, "worker-a", "heartbeat")
        assert result == {
            "agent_id": "worker-a",
            "accepted": True,
            "authority": "OMEGA-OMNISHIELD-GENESIS",
        }
    finally:
        server.close()


def test_worker_ipc_only_exposes_own_task_status(tmp_path):
    director, server, credential_a, credential_b = _setup(tmp_path)
    director.assign(
        "task-a", "worker-a", "read assigned resource",
        frozenset({"read"}), frozenset({"resource:a"}),
    )
    server.start()
    try:
        result = worker_ipc_request(
            server.socket_path, credential_a, "worker-a", "task_status", "task-a"
        )
        assert result["task_id"] == "task-a"
        assert result["state"] == "ACTIVE"
        with pytest.raises(IPCError, match="rejected"):
            worker_ipc_request(
                server.socket_path, credential_b, "worker-b", "task_status", "task-a"
            )
    finally:
        server.close()


def test_worker_ipc_rejects_wrong_agent_credential(tmp_path):
    _director, server, _credential, other = _setup(tmp_path)
    server.start()
    try:
        with pytest.raises(IPCError, match="rejected"):
            worker_ipc_request(server.socket_path, other, "worker-a", "heartbeat")
    finally:
        server.close()


def test_worker_ipc_rejects_replayed_nonce(tmp_path):
    _director, server, credential, _other = _setup(tmp_path)
    unsigned = {
        "agent_id": "worker-a",
        "operation": "heartbeat",
        "task_id": None,
        "nonce": "a" * 32,
        "timestamp": int(time.time()),
    }
    payload = dict(unsigned)
    payload["mac"] = hmac.new(
        credential,
        json.dumps(unsigned, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii"),
        hashlib.sha256,
    ).hexdigest()
    assert server._handle(payload)["accepted"] is True
    with pytest.raises(IPCError, match="replay"):
        server._handle(payload)


def test_worker_ipc_socket_is_private_and_removed_on_close(tmp_path):
    _director, server, _credential, _other = _setup(tmp_path)
    server.start()
    try:
        assert stat.S_IMODE(server.socket_path.stat().st_mode) == 0o600
    finally:
        path = server.socket_path
        server.close()
    assert not path.exists()


def test_worker_ipc_refuses_insecure_parent_directory(tmp_path):
    director, _server, credential, _other = _setup(tmp_path)
    # Use a short relative path so the Termux long-path fallback does not
    # redirect the socket into the sticky system temp directory.
    parent = Path(f"ipc-insecure-{tmp_path.name}")
    parent.mkdir(mode=0o700)
    parent.chmod(0o755)
    try:
        assert stat.S_IMODE(parent.stat().st_mode) & 0o077
        server = AgentIPCServer(
            parent / "omega.sock",
            director,
            {"worker-a": credential},
        )
        with pytest.raises(PermissionError, match="private or a sticky system temp directory"):
            server.start()
    finally:
        parent.rmdir()


def test_worker_ipc_rejects_short_credentials(tmp_path):
    director = OmegaDirector()
    with pytest.raises(ValueError, match="32 random bytes"):
        AgentIPCServer(tmp_path / "omega.sock", director, {"worker": b"short"})


def test_worker_ipc_rejects_unapproved_operations(tmp_path):
    _director, server, credential, _other = _setup(tmp_path)
    with pytest.raises(IPCError, match="not exposed"):
        worker_ipc_request(server.socket_path, credential, "worker-a", "register_agent")


def test_worker_ipc_rejects_task_owned_by_another_agent(tmp_path):
    director, server, credential, _other = _setup(tmp_path)
    director.assign(
        "task-b", "worker-b", "other worker task",
        frozenset({"read"}), frozenset({"resource:b"}),
    )
    server.start()
    try:
        with pytest.raises(IPCError, match="rejected"):
            worker_ipc_request(
                server.socket_path, credential, "worker-a", "task_status", "task-b"
            )
    finally:
        server.close()


def test_worker_ipc_uses_short_fallback_for_long_termux_paths(tmp_path):
    _director, server, credential, _other = _setup(tmp_path)
    requested = tmp_path / ("deep-" * 30) / "omega.sock"
    long_server = AgentIPCServer(
        requested,
        server.director,
        {"worker-a": credential},
    )
    assert len(os.fsencode(long_server.socket_path)) < 108
    assert long_server.socket_path != requested
    long_server.start()
    try:
        result = worker_ipc_request(
            long_server.socket_path, credential, "worker-a", "heartbeat"
        )
        assert result["accepted"] is True
    finally:
        long_server.close()


def test_omega_rotates_and_revokes_live_ipc_credentials(tmp_path):
    director = OmegaDirector(
        revocations=RevocationRegistry(tmp_path / "revocations.sqlite3"),
        audit=AuditLog(tmp_path / "audit.jsonl"),
        state_database=tmp_path / "omega.sqlite3",
        credential_database=tmp_path / "credentials.sqlite3",
    )
    director.register_agent(AgentProfile("key-agent", "worker", frozenset({"read"})))
    initial = os.urandom(32)
    server = AgentIPCServer(tmp_path / "private" / "keys.sock", director, {"key-agent": initial})
    director.attach_ipc_server(server)
    server.start()
    try:
        issued = director.issue_agent_credential("key-agent")
        assert worker_ipc_request(server.socket_path, issued, "key-agent", "heartbeat")["accepted"]
        with pytest.raises(IPCError, match="rejected"):
            worker_ipc_request(server.socket_path, initial, "key-agent", "heartbeat")

        rotated = director.rotate_agent_credential("key-agent")
        with pytest.raises(IPCError, match="rejected"):
            worker_ipc_request(server.socket_path, issued, "key-agent", "heartbeat")
        assert worker_ipc_request(server.socket_path, rotated, "key-agent", "heartbeat")["accepted"]

        director.revoke_agent_credential("key-agent")
        with pytest.raises(IPCError, match="rejected"):
            worker_ipc_request(server.socket_path, rotated, "key-agent", "heartbeat")
    finally:
        server.close()


def test_omega_restores_persisted_agent_credential_after_restart(tmp_path):
    revocations = tmp_path / "revocations.sqlite3"
    state = tmp_path / "omega.sqlite3"
    credentials = tmp_path / "credentials.sqlite3"
    first = OmegaDirector(
        revocations=RevocationRegistry(revocations),
        state_database=state,
        credential_database=credentials,
    )
    first.register_agent(AgentProfile("restart-agent", "worker", frozenset({"read"})))
    saved = first.issue_agent_credential("restart-agent")

    restarted = OmegaDirector(
        revocations=RevocationRegistry(revocations),
        state_database=state,
        credential_database=credentials,
    )
    server = AgentIPCServer(
        tmp_path / "private" / "restart.sock", restarted, {"restart-agent": os.urandom(32)}
    )
    restarted.attach_ipc_server(server)
    server.start()
    try:
        assert worker_ipc_request(
            server.socket_path, saved, "restart-agent", "heartbeat"
        )["accepted"]
    finally:
        server.close()


def test_worker_ipc_persistent_nonce_replay_survives_server_restart(tmp_path):
    director, _server, credential, _other = _setup(tmp_path)
    database = tmp_path / "private" / "ipc-nonces.sqlite3"
    unsigned = {
        "agent_id": "worker-a",
        "operation": "heartbeat",
        "task_id": None,
        "nonce": "b" * 32,
        "timestamp": int(time.time()),
    }
    payload = dict(unsigned)
    payload["mac"] = hmac.new(
        credential,
        json.dumps(unsigned, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii"),
        hashlib.sha256,
    ).hexdigest()
    first = AgentIPCServer(
        tmp_path / "private" / "first.sock", director,
        {"worker-a": credential}, nonce_database=database,
    )
    assert first._handle(payload)["accepted"] is True
    restarted = AgentIPCServer(
        tmp_path / "private" / "second.sock", director,
        {"worker-a": credential}, nonce_database=database,
    )
    with pytest.raises(IPCError, match="replay"):
        restarted._handle(payload)
    assert database.stat().st_mode & 0o777 == 0o600
