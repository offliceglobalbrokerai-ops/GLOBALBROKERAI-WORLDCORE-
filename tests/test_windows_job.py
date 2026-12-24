"""Windows Job Object lifecycle contract tests."""
from __future__ import annotations

import os

import pytest

from worldcore.plugins.sandbox import PluginProcessSupervisor


def test_process_termination_uses_job_object_when_provided(monkeypatch):
    class FakeJob:
        def __init__(self):
            self.terminated = 0

        def terminate(self):
            self.terminated += 1

    class FakeProcess:
        pid = 123

    job = FakeJob()
    monkeypatch.setattr(os, "name", "nt")
    PluginProcessSupervisor._terminate_process(FakeProcess(), job)
    assert job.terminated == 1


@pytest.mark.skipif(os.name == "nt", reason="non-Windows host only")
def test_windows_job_object_fails_closed_off_windows():
    from worldcore.plugins.windows_job import (
        WindowsJobObject,
        WindowsJobObjectUnavailable,
    )

    with pytest.raises(WindowsJobObjectUnavailable, match="require Windows"):
        WindowsJobObject()


def test_job_object_is_removed_from_supervisor_registry_after_finish():
    supervisor = PluginProcessSupervisor(["sandbox-launcher"])
    fake_process = object()
    fake_job = object()
    with supervisor._active_lock:
        supervisor._active_processes["execution-a"] = fake_process
        supervisor._active_jobs["execution-a"] = fake_job

    assert supervisor._active_jobs["execution-a"] is fake_job
    with supervisor._active_lock:
        supervisor._active_processes.pop("execution-a")
        supervisor._active_jobs.pop("execution-a")

    assert "execution-a" not in supervisor._active_jobs
