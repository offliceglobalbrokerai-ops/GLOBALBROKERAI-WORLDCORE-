from __future__ import annotations

import sys
import time

import pytest

from worldcore.omega.supervisor import (
    AgentProcessSupervisor,
    SupervisorError,
    WorkerLaunch,
    WorkerLimits,
)


def _supervisor(tmp_path, audit=None):
    return AgentProcessSupervisor(
        tmp_path / "omega-state",
        (sys.executable,),
        audit=audit,
    )


@pytest.mark.parametrize(
    "field",
    ["cpu_seconds", "address_space_bytes", "file_size_bytes", "open_files", "processes"],
)
@pytest.mark.parametrize("value", [0, -1, True, 1.5, "10"])
def test_worker_limits_reject_non_positive_or_non_integer_values(field, value):
    with pytest.raises(ValueError):
        WorkerLimits(**{field: value})


def test_worker_rejects_non_tuple_arguments_before_process_creation(tmp_path):
    supervisor = _supervisor(tmp_path)
    with pytest.raises(ValueError, match="tuple of NUL-free strings"):
        supervisor.start(WorkerLaunch("bad-args", sys.executable, ["-c", "pass"]))
    supervisor.close()


def test_worker_rejects_nul_in_argument_before_process_creation(tmp_path):
    supervisor = _supervisor(tmp_path)
    with pytest.raises(ValueError, match="NUL-free strings"):
        supervisor.start(WorkerLaunch("nul-arg", sys.executable, ("-c", "pass\x00")))
    supervisor.close()


@pytest.mark.parametrize(
    "environment",
    [
        {"lowercase": "value"},
        {"LANG": "bad\x00value"},
        {"PATH": "/tmp"},
        {"PYTHONPATH": "/tmp"},
    ],
)
def test_worker_environment_is_strictly_allowlisted(tmp_path, environment):
    supervisor = _supervisor(tmp_path)
    with pytest.raises(ValueError):
        supervisor.start(
            WorkerLaunch("bad-env", sys.executable, ("-c", "pass"), environment=environment)
        )
    supervisor.close()


def test_stop_rejects_out_of_range_grace_period(tmp_path):
    supervisor = _supervisor(tmp_path)
    supervisor.start(WorkerLaunch("grace-check", sys.executable, ("-c", "import time; time.sleep(30)")))
    try:
        with pytest.raises(ValueError, match="between 0 and 30"):
            supervisor.stop("grace-check", grace_seconds=31)
        with pytest.raises(ValueError, match="between 0 and 30"):
            supervisor.stop("grace-check", grace_seconds=-1)
    finally:
        supervisor.close()


def test_stop_all_terminates_every_registered_worker(tmp_path):
    supervisor = _supervisor(tmp_path)
    for agent_id in ("worker-one", "worker-two"):
        supervisor.start(
            WorkerLaunch(agent_id, sys.executable, ("-c", "import time; time.sleep(30)"))
        )
    statuses = supervisor.stop_all(grace_seconds=0.2)
    assert {status.agent_id for status in statuses} == {"worker-one", "worker-two"}
    assert all(not status.running for status in statuses)
    assert all(status.return_code is not None for status in statuses)
    supervisor.close()


def test_audit_records_omega_authority_for_worker_lifecycle(tmp_path):
    events = []
    supervisor = _supervisor(
        tmp_path,
        audit=lambda event, data: events.append((event, data)),
    )
    supervisor.start(
        WorkerLaunch("audited-worker", sys.executable, ("-c", "import time; time.sleep(30)"))
    )
    supervisor.stop("audited-worker", grace_seconds=0.2)
    assert [event for event, _ in events] == ["worker.started", "worker.stopped"]
    assert all(
        data.get("authority") == "OMEGA-OMNISHIELD-GENESIS"
        for _, data in events
    )
    supervisor.close()
