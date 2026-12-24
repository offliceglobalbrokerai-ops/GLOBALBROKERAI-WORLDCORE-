"""Shutdown fencing regressions for the external plugin process supervisor."""
from __future__ import annotations

import pytest

from worldcore.plugins.sandbox import PluginProcessSupervisor, SandboxExecutionError


class _Process:
    pid = 12345


def test_shutdown_fences_starting_process_and_rejects_future_launches(tmp_path):
    supervisor = PluginProcessSupervisor(["sandbox-launcher"])
    with supervisor._active_lock:
        supervisor._starting_ids.add("starting-exec")

    result = supervisor.shutdown()

    assert result == {
        "active_processes_seen": 0,
        "starting_processes_fenced": 1,
        "termination_requests_confirmed": 0,
        "termination_failures": 0,
    }
    assert "starting-exec" in supervisor._cancelled_ids
    assert supervisor._closed is True


def test_shutdown_terminates_registered_processes(tmp_path, monkeypatch):
    supervisor = PluginProcessSupervisor(["sandbox-launcher"])
    process = _Process()
    terminated = []
    monkeypatch.setattr(
        supervisor, "_terminate_process",
        lambda item: terminated.append(item.pid),
    )
    with supervisor._active_lock:
        supervisor._active_processes["active-exec"] = process

    result = supervisor.shutdown()

    assert terminated == [process.pid]
    assert result["active_processes_seen"] == 1
    assert result["termination_requests_confirmed"] == 1
    assert result["termination_failures"] == 0
    assert "active-exec" in supervisor._cancelled_ids


def test_shutdown_is_idempotent_and_blocks_new_launches(tmp_path):
    (tmp_path / "main.py").write_text("pass\\n", encoding="utf-8")
    supervisor = PluginProcessSupervisor(["sandbox-launcher"])
    first = supervisor.shutdown()
    second = supervisor.shutdown()

    assert first["termination_failures"] == 0
    assert second["active_processes_seen"] == 0
    with pytest.raises(SandboxExecutionError, match="shutting down"):
        supervisor.execute(
            plugin_id="plugin.sample",
            version="1.0.0",
            package_root=tmp_path,
            entrypoint="main.py",
            payload={},
            execution_id="after-shutdown",
        )
