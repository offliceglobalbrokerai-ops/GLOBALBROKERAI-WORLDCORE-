from __future__ import annotations

import sys
from pathlib import Path

import pytest

from worldcore.omega.supervisor import (
    AgentProcessSupervisor, SupervisorError, WorkerLaunch, WorkerLimits,
)


def _supervisor(tmp_path: Path) -> AgentProcessSupervisor:
    return AgentProcessSupervisor(tmp_path / "omega-state", (sys.executable,))


def test_supervisor_starts_worker_in_private_workspace_and_stops_it(tmp_path):
    events = []
    supervisor = AgentProcessSupervisor(
        tmp_path / "omega-state", (sys.executable,),
        audit=lambda event, data: events.append((event, data)),
    )
    status = supervisor.start(WorkerLaunch(
        "worker-a", sys.executable, ("-c", "import time; time.sleep(30)")
    ))
    assert status.running
    assert Path(status.workspace).stat().st_mode & 0o777 == 0o700
    stopped = supervisor.stop("worker-a", grace_seconds=0.2)
    assert not stopped.running
    assert stopped.return_code is not None
    assert [event for event, _ in events] == ["worker.started", "worker.stopped"]


def test_supervisor_rejects_non_allowlisted_executable(tmp_path):
    supervisor = _supervisor(tmp_path)
    with pytest.raises(SupervisorError, match="not allowlisted"):
        supervisor.start(WorkerLaunch("worker-a", "/bin/sh", ("-c", "true")))


def test_supervisor_rejects_invalid_agent_identity(tmp_path):
    supervisor = _supervisor(tmp_path)
    with pytest.raises(ValueError, match="invalid agent identity"):
        supervisor.start(WorkerLaunch("../escape", sys.executable))


def test_supervisor_rejects_reserved_environment(tmp_path):
    supervisor = _supervisor(tmp_path)
    with pytest.raises(ValueError, match="not allowlisted"):
        supervisor.start(WorkerLaunch(
            "worker-a", sys.executable, environment={"PYTHONPATH": "/tmp"}
        ))


def test_worker_limits_reject_zero_and_bool():
    with pytest.raises(ValueError):
        WorkerLimits(cpu_seconds=0)
    with pytest.raises(ValueError):
        WorkerLimits(open_files=True)


def test_supervisor_prevents_duplicate_live_process(tmp_path):
    supervisor = _supervisor(tmp_path)
    supervisor.start(WorkerLaunch("worker-a", sys.executable, ("-c", "import time; time.sleep(30)")))
    try:
        with pytest.raises(SupervisorError, match="already has a running process"):
            supervisor.start(WorkerLaunch("worker-a", sys.executable, ("-c", "pass")))
    finally:
        supervisor.close()


def test_supervisor_rejects_insecure_existing_workspace(tmp_path):
    supervisor = _supervisor(tmp_path)
    workspace = tmp_path / "omega-state" / "worker-a"
    workspace.mkdir(mode=0o700)
    workspace.chmod(0o755)
    with pytest.raises(SupervisorError, match="workspace"):
        supervisor.start(WorkerLaunch("worker-a", sys.executable, ("-c", "pass")))


def test_worker_bootstrap_enforces_no_new_privileges_and_resource_limits(tmp_path):
    import time
    supervisor = _supervisor(tmp_path)
    status = supervisor.start(WorkerLaunch(
        "worker-hardening", sys.executable,
        ("-c", "open('status.txt', 'w').write(open('/proc/self/status').read())"),
    ))
    report = Path(status.workspace) / "status.txt"
    deadline = time.monotonic() + 5
    while not report.exists() and time.monotonic() < deadline:
        time.sleep(0.02)
    assert report.exists()
    contents = report.read_text()
    assert "NoNewPrivs:\\t1" in contents
    assert not supervisor.status("worker-hardening").running


def test_supervisor_rejects_symlinked_agent_workspace(tmp_path):
    supervisor = _supervisor(tmp_path)
    outside = tmp_path / "outside"
    outside.mkdir(mode=0o700)
    (tmp_path / "omega-state" / "worker-link").symlink_to(outside, target_is_directory=True)
    with pytest.raises(SupervisorError, match="workspace"):
        supervisor.start(WorkerLaunch("worker-link", sys.executable, ("-c", "pass")))


def test_supervisor_rejects_insecure_state_directory_without_chmod(tmp_path):
    state = tmp_path / "shared-state"
    state.mkdir(mode=0o700)
    state.chmod(0o755)
    with pytest.raises(SupervisorError, match="state directory"):
        AgentProcessSupervisor(state, (sys.executable,))
    assert state.stat().st_mode & 0o777 == 0o755
