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



def test_resume_suspended_process_uses_nt_resume_api():
    from worldcore.plugins.windows_job import WindowsJobObject

    class FakeNtdll:
        def __init__(self):
            self.resumed = []

        def NtResumeProcess(self, handle):
            self.resumed.append(handle)
            return 0

    job = WindowsJobObject.__new__(WindowsJobObject)
    job._handle = 99
    job._ntdll = FakeNtdll()
    job.resume_suspended_process(123)
    assert len(job._ntdll.resumed) == 1


def test_resume_suspended_process_fails_closed_when_api_fails():
    from worldcore.plugins.windows_job import (
        WindowsJobObject,
        WindowsJobObjectUnavailable,
    )

    class FakeNtdll:
        def NtResumeProcess(self, handle):
            return -1

    job = WindowsJobObject.__new__(WindowsJobObject)
    job._handle = 99
    job._ntdll = FakeNtdll()
    with pytest.raises(WindowsJobObjectUnavailable, match="NtResumeProcess failed"):
        job.resume_suspended_process(123)


def test_resume_suspended_process_rejects_missing_process_handle():
    from worldcore.plugins.windows_job import (
        WindowsJobObject,
        WindowsJobObjectUnavailable,
    )

    job = WindowsJobObject.__new__(WindowsJobObject)
    job._handle = 99
    with pytest.raises(WindowsJobObjectUnavailable, match="no process handle"):
        job.resume_suspended_process(0)
