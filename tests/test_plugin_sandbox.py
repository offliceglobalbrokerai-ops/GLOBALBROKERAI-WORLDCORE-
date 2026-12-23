import sys
import threading
import time

import pytest

from worldcore.plugins.sandbox import (
    PluginProcessSupervisor,
    SandboxExecutionError,
    SandboxUnavailableError,
)


def test_plugin_execution_is_disabled_without_external_launcher(tmp_path):
    supervisor = PluginProcessSupervisor()
    with pytest.raises(SandboxUnavailableError):
        supervisor.execute(
            plugin_id="sample.plugin",
            version="1.0.0",
            package_root=tmp_path,
            entrypoint="main.py",
            payload={},
        )


def test_supervisor_uses_explicit_argv_and_json_protocol(tmp_path):
    (tmp_path / "main.py").write_text("# plugin entrypoint is data for the launcher\n")
    launcher = [
        sys.executable,
        "-c",
        ("import json,sys; request=json.load(sys.stdin); "
         "print(json.dumps({'protocol':request['protocol'],'plugin':request['plugin_id']}))"),
    ]
    supervisor = PluginProcessSupervisor(launcher, enforcement_verifier=lambda argv: True)
    result = supervisor.execute(
        plugin_id="sample.plugin",
        version="1.0.0",
        package_root=tmp_path,
        entrypoint="main.py",
        payload={"value": 7},
    )
    assert result.output == {"protocol": "worldcore.plugin.v1", "plugin": "sample.plugin"}


def test_supervisor_rejects_path_traversal(tmp_path):
    supervisor = PluginProcessSupervisor(
        [sys.executable, "-c", "print('{}')"],
        enforcement_verifier=lambda argv: True,
    )
    with pytest.raises(ValueError, match="safe relative"):
        supervisor.execute(
            plugin_id="sample.plugin",
            version="1.0.0",
            package_root=tmp_path,
            entrypoint="../outside.py",
            payload={},
        )


def test_supervisor_enforces_timeout(tmp_path):
    (tmp_path / "main.py").write_text("# placeholder\n")
    supervisor = PluginProcessSupervisor(
        [sys.executable, "-c", "import time; time.sleep(2)"],
        timeout_seconds=0.05,
        enforcement_verifier=lambda argv: True,
    )
    with pytest.raises(SandboxExecutionError, match="time limit"):
        supervisor.execute(
            plugin_id="sample.plugin",
            version="1.0.0",
            package_root=tmp_path,
            entrypoint="main.py",
            payload={},
        )


def test_supervisor_stops_process_when_output_exceeds_limit(tmp_path):
    (tmp_path / "main.py").write_text("# placeholder\\n")
    supervisor = PluginProcessSupervisor(
        [sys.executable, "-c", "import sys; sys.stdout.write('x' * 1000000)"],
        max_output_bytes=1024,
        enforcement_verifier=lambda argv: True,
    )
    with pytest.raises(SandboxExecutionError, match="output exceeded"):
        supervisor.execute(
            plugin_id="sample.plugin",
            version="1.0.0",
            package_root=tmp_path,
            entrypoint="main.py",
            payload={},
        )


def test_supervisor_terminates_descendants_that_inherit_output_pipes(tmp_path):
    (tmp_path / "main.py").write_text("# placeholder\\n")
    launcher = [
        sys.executable,
        "-c",
        (
            "import json,subprocess,sys; "
            "subprocess.Popen([sys.executable,'-c','import time; time.sleep(10)']); "
            "print(json.dumps({'ok':True}))"
        ),
    ]
    supervisor = PluginProcessSupervisor(
        launcher, timeout_seconds=2, enforcement_verifier=lambda argv: True
    )
    result = supervisor.execute(
        plugin_id="sample.plugin",
        version="1.0.0",
        package_root=tmp_path,
        entrypoint="main.py",
        payload={},
    )
    assert result.output == {"ok": True}


def test_supervisor_bounds_serialized_request_size(tmp_path):
    (tmp_path / "main.py").write_text("# placeholder\\n")
    supervisor = PluginProcessSupervisor(
        [sys.executable, "-c", "print('{}')"], max_input_bytes=32,
        enforcement_verifier=lambda argv: True,
    )
    with pytest.raises(SandboxExecutionError, match="input limit"):
        supervisor.execute(
            plugin_id="sample.plugin",
            version="1.0.0",
            package_root=tmp_path,
            entrypoint="main.py",
            payload={"large": "x" * 100},
        )


def test_supervisor_enforces_one_combined_stdout_stderr_budget(tmp_path):
    (tmp_path / "main.py").write_text("# placeholder\\n")
    launcher = [
        sys.executable,
        "-c",
        (
            "import sys; "
            "sys.stdout.write('o' * 700); sys.stdout.flush(); "
            "sys.stderr.write('e' * 700); sys.stderr.flush()"
        ),
    ]
    supervisor = PluginProcessSupervisor(
        launcher,
        max_output_bytes=1024,
        enforcement_verifier=lambda argv: True,
    )
    with pytest.raises(SandboxExecutionError, match="output exceeded"):
        supervisor.execute(
            plugin_id="sample.plugin",
            version="1.0.0",
            package_root=tmp_path,
            entrypoint="main.py",
            payload={},
        )


def test_supervisor_terminates_active_process_for_exact_tenant_plugin(tmp_path):
    (tmp_path / "main.py").write_text("# placeholder\\n")
    supervisor = PluginProcessSupervisor(
        [sys.executable, "-c", "import time; time.sleep(10)"],
        timeout_seconds=5,
        enforcement_verifier=lambda argv: True,
    )
    failures = []

    def run_plugin():
        try:
            supervisor.execute(
                tenant_id="tenant-a",
                plugin_id="sample.plugin",
                version="1.0.0",
                package_root=tmp_path,
                entrypoint="main.py",
                payload={},
            )
        except Exception as exc:
            failures.append(exc)

    worker = threading.Thread(target=run_plugin)
    worker.start()
    deadline = time.monotonic() + 2
    while time.monotonic() < deadline:
        with supervisor._active_lock:
            active = bool(supervisor._active.get(("tenant-a", "sample.plugin")))
        if active:
            break
        time.sleep(0.01)
    assert active, "plugin process did not register as active"

    assert supervisor.terminate_plugin("tenant-a", "sample.plugin") == 1
    worker.join(timeout=2)
    assert not worker.is_alive()
    assert failures
    assert isinstance(failures[0], SandboxExecutionError)
    with supervisor._active_lock:
        assert not supervisor._active.get(("tenant-a", "sample.plugin"))


def test_termination_invalidates_process_still_in_launch_window(tmp_path, monkeypatch):
    import worldcore.plugins.sandbox as sandbox_module

    (tmp_path / "main.py").write_text("# placeholder\\n")
    real_popen = sandbox_module.subprocess.Popen
    launch_entered = threading.Event()
    allow_launch = threading.Event()
    failures = []

    def delayed_popen(*args, **kwargs):
        launch_entered.set()
        assert allow_launch.wait(timeout=2)
        return real_popen(*args, **kwargs)

    monkeypatch.setattr(sandbox_module.subprocess, "Popen", delayed_popen)
    supervisor = PluginProcessSupervisor(
        [sys.executable, "-c", "import time; time.sleep(10)"],
        timeout_seconds=5,
        enforcement_verifier=lambda argv: True,
    )

    def run_plugin():
        try:
            supervisor.execute(
                tenant_id="tenant-a",
                plugin_id="sample.plugin",
                version="1.0.0",
                package_root=tmp_path,
                entrypoint="main.py",
                payload={},
            )
        except Exception as exc:
            failures.append(exc)

    worker = threading.Thread(target=run_plugin)
    worker.start()
    assert launch_entered.wait(timeout=2)
    assert supervisor.terminate_plugin("tenant-a", "sample.plugin") == 0
    allow_launch.set()
    worker.join(timeout=2)

    assert not worker.is_alive()
    assert failures
    assert isinstance(failures[0], SandboxExecutionError)
    with supervisor._active_lock:
        assert not supervisor._active.get(("tenant-a", "sample.plugin"))


def test_termination_is_scoped_to_one_tenant_not_other_tenants(tmp_path):
    (tmp_path / "main.py").write_text("# placeholder\\n")
    supervisor = PluginProcessSupervisor(
        [sys.executable, "-c", "import time; time.sleep(10)"],
        timeout_seconds=5,
        enforcement_verifier=lambda argv: True,
    )
    outcomes = {}

    def run_for(tenant_id):
        try:
            supervisor.execute(
                tenant_id=tenant_id,
                plugin_id="sample.plugin",
                version="1.0.0",
                package_root=tmp_path,
                entrypoint="main.py",
                payload={},
            )
            outcomes[tenant_id] = "completed"
        except SandboxExecutionError:
            outcomes[tenant_id] = "terminated"

    first = threading.Thread(target=run_for, args=("tenant-a",))
    second = threading.Thread(target=run_for, args=("tenant-b",))
    first.start()
    second.start()
    deadline = time.monotonic() + 2
    while time.monotonic() < deadline:
        with supervisor._active_lock:
            ready = all(
                supervisor._active.get((tenant, "sample.plugin"))
                for tenant in ("tenant-a", "tenant-b")
            )
        if ready:
            break
        time.sleep(0.01)
    assert ready, "both tenant processes did not register"

    assert supervisor.terminate_plugin("tenant-a", "sample.plugin") == 1
    first.join(timeout=2)
    assert not first.is_alive()
    assert second.is_alive()
    assert outcomes.get("tenant-a") == "terminated"

    assert supervisor.terminate_plugin("tenant-b", "sample.plugin") == 1
    second.join(timeout=2)
    assert not second.is_alive()
    assert outcomes.get("tenant-b") == "terminated"


@pytest.mark.parametrize("generation", [True, -1, 1.5, "1"])
def test_supervisor_rejects_malformed_expected_cancellation_generation(tmp_path, generation):
    (tmp_path / "main.py").write_text("# placeholder\\n")
    supervisor = PluginProcessSupervisor(
        [sys.executable, "-c", "print('{}')"],
        enforcement_verifier=lambda argv: True,
    )
    with pytest.raises(ValueError, match="expected_generation"):
        supervisor.execute(
            tenant_id="tenant-a",
            expected_generation=generation,
            plugin_id="sample.plugin",
            version="1.0.0",
            package_root=tmp_path,
            entrypoint="main.py",
            payload={},
        )


def test_termination_fails_closed_when_process_group_and_fallback_cannot_be_signaled(
    tmp_path, monkeypatch
):
    import worldcore.plugins.sandbox as sandbox_module

    class UnsignalableProcess:
        pid = 123456

        @staticmethod
        def kill():
            raise PermissionError("process kill denied")

    def deny_group_signal(*args, **kwargs):
        raise PermissionError("process group signal denied")

    monkeypatch.setattr(sandbox_module.os, "killpg", deny_group_signal)
    supervisor = PluginProcessSupervisor()
    with pytest.raises(SandboxExecutionError, match="unable to signal"):
        supervisor._terminate_process_tree(UnsignalableProcess())


def test_termination_fails_closed_when_process_group_status_cannot_be_verified(
    tmp_path, monkeypatch
):
    import worldcore.plugins.sandbox as sandbox_module

    class ProcessWithUnverifiableGroup:
        pid = 123457

        @staticmethod
        def wait(timeout=None):
            return 0

    def signal_then_deny_probe(pid, sig):
        if sig == sandbox_module.signal.SIGKILL:
            return None
        raise PermissionError("process group status denied")

    monkeypatch.setattr(sandbox_module.os, "killpg", signal_then_deny_probe)
    supervisor = PluginProcessSupervisor()
    process = ProcessWithUnverifiableGroup()
    with supervisor._active_lock:
        supervisor._active[("tenant-a", "plugin-a")].add(process)
    with pytest.raises(SandboxExecutionError, match="unable to verify"):
        supervisor.terminate_plugin("tenant-a", "plugin-a")



def test_supervisor_stops_running_process_when_durable_authorization_is_revoked(tmp_path):
    (tmp_path / "main.py").write_text("# placeholder\\n")
    revoked = threading.Event()
    supervisor = PluginProcessSupervisor(
        [sys.executable, "-c", "import time; time.sleep(10)"],
        timeout_seconds=5,
        enforcement_verifier=lambda argv: True,
    )
    failures = []

    def run_plugin():
        try:
            supervisor.execute(
                tenant_id="tenant-a",
                plugin_id="sample.plugin",
                version="1.0.0",
                package_root=tmp_path,
                entrypoint="main.py",
                payload={},
                authorization_check=lambda: not revoked.is_set(),
            )
        except Exception as exc:
            failures.append(exc)

    worker = threading.Thread(target=run_plugin)
    worker.start()
    deadline = time.monotonic() + 2
    active = False
    while time.monotonic() < deadline:
        with supervisor._active_lock:
            active = bool(supervisor._active.get(("tenant-a", "sample.plugin")))
        if active:
            break
        time.sleep(0.01)
    assert active, "plugin process did not register as active"

    revoked.set()
    worker.join(timeout=3)
    assert not worker.is_alive()
    assert len(failures) == 1
    assert isinstance(failures[0], SandboxExecutionError)
    assert "revoked while running" in str(failures[0])



def test_orphan_recovery_kills_only_matching_process_identity(monkeypatch):
    import os
    import signal
    import worldcore.plugins.sandbox as sandbox_module

    host = {
        "pid": os.getpid(), "process_group": os.getpid(),
        "start_ticks": 10, "uid": 1000,
        "machine_id": "machine-a", "boot_id": "boot-a",
    }
    recorded = {
        "execution_id": "exec-1", "pid": 43210, "process_group": 43210,
        "start_ticks": 77, "uid": 1000,
        "owner_pid": 49999, "owner_start_ticks": 66, "owner_uid": 1000,
        "machine_id": "machine-a", "boot_id": "boot-a",
    }
    process = {**recorded, "pid": 43210}
    monkeypatch.setattr(
        sandbox_module, "linux_process_identity",
        lambda pid: host if pid == os.getpid() else process,
    )
    signals = []

    def fake_killpg(pgid, sig):
        signals.append((pgid, sig))
        if sig == 0:
            raise ProcessLookupError

    monkeypatch.setattr(sandbox_module.os, "killpg", fake_killpg)
    removed = []
    report = PluginProcessSupervisor().recover_orphaned_processes(
        [recorded], removed.append
    )
    assert report == {
        "status": "complete", "terminated": 1, "stale": 0, "active": 0, "unresolved": 0
    }
    assert signals == [(43210, signal.SIGKILL), (43210, 0)]
    assert removed == ["exec-1"]


def test_orphan_recovery_does_not_kill_reused_pid(monkeypatch):
    import os
    import worldcore.plugins.sandbox as sandbox_module

    host = {
        "pid": os.getpid(), "process_group": os.getpid(),
        "start_ticks": 10, "uid": 1000,
        "machine_id": "machine-a", "boot_id": "boot-a",
    }
    recorded = {
        "execution_id": "exec-reused", "pid": 43211, "process_group": 43211,
        "start_ticks": 77, "uid": 1000,
        "owner_pid": 49997, "owner_start_ticks": 66, "owner_uid": 1000,
        "machine_id": "machine-a", "boot_id": "boot-a",
    }
    reused = {**recorded, "start_ticks": 999}
    monkeypatch.setattr(
        sandbox_module, "linux_process_identity",
        lambda pid: host if pid == os.getpid() else reused,
    )
    def probe_only(pgid, sig):
        if sig == 0:
            raise ProcessLookupError
        pytest.fail("a reused PID must never be signaled")

    monkeypatch.setattr(sandbox_module.os, "killpg", probe_only)
    removed = []
    report = PluginProcessSupervisor().recover_orphaned_processes(
        [recorded], removed.append
    )
    assert report == {
        "status": "complete", "terminated": 0, "stale": 1, "active": 0, "unresolved": 0
    }
    assert removed == ["exec-reused"]


def test_orphan_recovery_ignores_records_from_other_hosts(monkeypatch):
    import os
    import worldcore.plugins.sandbox as sandbox_module

    host = {
        "pid": os.getpid(), "process_group": os.getpid(),
        "start_ticks": 10, "uid": 1000,
        "machine_id": "machine-a", "boot_id": "boot-a",
    }
    monkeypatch.setattr(sandbox_module, "linux_process_identity", lambda pid: host)
    monkeypatch.setattr(
        sandbox_module.os, "killpg",
        lambda *args: pytest.fail("records from another host must not be signaled"),
    )
    removed = []
    record = {
        "execution_id": "exec-remote", "pid": 43212, "process_group": 43212,
        "start_ticks": 77, "uid": 1000,
        "machine_id": "machine-b", "boot_id": "boot-b",
    }
    report = PluginProcessSupervisor().recover_orphaned_processes(
        [record], removed.append
    )
    assert report == {
        "status": "complete", "terminated": 0, "stale": 0, "active": 0, "unresolved": 0
    }
    assert removed == []



def test_orphan_recovery_preserves_process_owned_by_live_worker(monkeypatch):
    import os
    import worldcore.plugins.sandbox as sandbox_module

    host = {
        "pid": os.getpid(), "process_group": os.getpid(),
        "start_ticks": 10, "uid": 1000,
        "machine_id": "machine-a", "boot_id": "boot-a",
    }
    owner = {
        "pid": 43213, "process_group": 43213,
        "start_ticks": 88, "uid": 1000,
        "machine_id": "machine-a", "boot_id": "boot-a",
    }
    plugin = {
        "pid": 43214, "process_group": 43214,
        "start_ticks": 77, "uid": 1000,
        "machine_id": "machine-a", "boot_id": "boot-a",
    }
    record = {
        "execution_id": "exec-live", "pid": 43214, "process_group": 43214,
        "start_ticks": 77, "uid": 1000,
        "owner_pid": 43213, "owner_start_ticks": 88, "owner_uid": 1000,
        "machine_id": "machine-a", "boot_id": "boot-a",
    }
    identities = {
        os.getpid(): host,
        43213: owner,
        43214: plugin,
    }
    monkeypatch.setattr(
        sandbox_module, "linux_process_identity",
        lambda pid: identities.get(pid),
    )
    monkeypatch.setattr(
        sandbox_module.os, "killpg",
        lambda *args: pytest.fail("live worker process must not be terminated"),
    )
    removed = []
    report = PluginProcessSupervisor().recover_orphaned_processes(
        [record], removed.append
    )
    assert report == {
        "status": "complete", "terminated": 0, "stale": 0, "active": 1, "unresolved": 0
    }
    assert removed == []


def test_orphan_recovery_retains_records_when_boot_identity_is_ambiguous(monkeypatch):
    import os
    import worldcore.plugins.sandbox as sandbox_module

    host = {
        "pid": os.getpid(), "process_group": os.getpid(),
        "start_ticks": 10, "uid": 1000,
        "machine_id": "machine-a", "boot_id": "boot-new",
    }
    monkeypatch.setattr(sandbox_module, "linux_process_identity", lambda pid: host)
    record = {
        "execution_id": "exec-old-boot", "pid": 43215, "process_group": 43215,
        "start_ticks": 77, "uid": 1000,
        "owner_pid": 49998, "owner_start_ticks": 66, "owner_uid": 1000,
        "machine_id": "machine-a", "boot_id": "boot-old",
    }
    monkeypatch.setattr(
        sandbox_module.os, "killpg",
        lambda *args: pytest.fail("ambiguous host boot identity must not signal"),
    )
    removed = []
    report = PluginProcessSupervisor().recover_orphaned_processes(
        [record], removed.append
    )
    assert report == {
        "status": "partial", "terminated": 0, "stale": 0, "active": 0, "unresolved": 1
    }
    assert removed == []



def test_orphan_recovery_retains_process_group_when_leader_is_gone(monkeypatch):
    import os
    import worldcore.plugins.sandbox as sandbox_module

    host = {
        "pid": os.getpid(), "process_group": os.getpid(),
        "start_ticks": 10, "uid": 1000,
        "machine_id": "machine-a", "boot_id": "boot-a",
    }
    record = {
        "execution_id": "exec-leader-gone", "pid": 43216, "process_group": 43216,
        "start_ticks": 77, "uid": 1000,
        "owner_pid": 49996, "owner_start_ticks": 66, "owner_uid": 1000,
        "machine_id": "machine-a", "boot_id": "boot-a",
    }
    monkeypatch.setattr(
        sandbox_module, "linux_process_identity",
        lambda pid: host if pid == os.getpid() else None,
    )

    def group_probe(pgid, sig):
        if sig == 0:
            return None
        pytest.fail("unverified process group must not be killed")

    monkeypatch.setattr(sandbox_module.os, "killpg", group_probe)
    removed = []
    report = PluginProcessSupervisor().recover_orphaned_processes(
        [record], removed.append
    )
    assert report == {
        "status": "partial", "terminated": 0, "stale": 0, "active": 0, "unresolved": 1
    }
    assert removed == []

@pytest.mark.parametrize(
    "field,value",
    [
        ("start_ticks", True),
        ("uid", True),
        ("owner_pid", 0),
        ("owner_pid", True),
        ("owner_start_ticks", 0),
        ("owner_start_ticks", True),
        ("owner_uid", True),
    ],
)
def test_orphan_recovery_retains_malformed_process_identity_records(
    monkeypatch, field, value
):
    import os
    import worldcore.plugins.sandbox as sandbox_module

    host = {
        "pid": os.getpid(), "process_group": os.getpid(),
        "start_ticks": 10, "uid": 1000,
        "machine_id": "machine-a", "boot_id": "boot-a",
    }
    process = {
        "pid": 43220, "process_group": 43220,
        "start_ticks": 77, "uid": 1000,
        "machine_id": "machine-a", "boot_id": "boot-a",
    }
    record = {
        "execution_id": "exec-malformed", "pid": 43220, "process_group": 43220,
        "start_ticks": 77, "uid": 1000,
        "owner_pid": 49990, "owner_start_ticks": 66, "owner_uid": 1000,
        "machine_id": "machine-a", "boot_id": "boot-a",
    }
    record[field] = value
    monkeypatch.setattr(
        sandbox_module, "linux_process_identity",
        lambda pid: host if pid == os.getpid() else process,
    )
    monkeypatch.setattr(
        sandbox_module.os, "killpg",
        lambda *args: pytest.fail("malformed identity must never authorize process signaling"),
    )
    removed = []
    report = PluginProcessSupervisor().recover_orphaned_processes(
        [record], removed.append
    )
    assert report == {
        "status": "partial", "terminated": 0, "stale": 0,
        "active": 0, "unresolved": 1,
    }
    assert removed == []

@pytest.mark.parametrize("timeout", [True, 0, -1, float("nan"), float("inf"), "1"])
def test_supervisor_rejects_invalid_timeout_configuration(timeout):
    with pytest.raises(ValueError, match="timeout_seconds"):
        PluginProcessSupervisor(timeout_seconds=timeout)


@pytest.mark.parametrize("limit", [True, 0, -1, 1.5, "1024"])
@pytest.mark.parametrize("argument", ["max_output_bytes", "max_input_bytes"])
def test_supervisor_rejects_invalid_byte_limits(limit, argument):
    with pytest.raises(ValueError, match=argument):
        PluginProcessSupervisor(**{argument: limit})


@pytest.mark.parametrize("launcher", ["python -m plugin", b"python", ["python", ""], ["python", "bad\x00arg"]])
def test_supervisor_rejects_malformed_launcher_arguments(launcher):
    with pytest.raises(ValueError, match="launcher"):
        PluginProcessSupervisor(launcher)

@pytest.mark.parametrize("payload", [[], "text", 7, None])
def test_supervisor_rejects_non_object_payload(tmp_path, payload):
    supervisor = PluginProcessSupervisor(
        [sys.executable, "-c", "print('{}')"],
        enforcement_verifier=lambda argv: True,
    )
    with pytest.raises(ValueError, match="payload"):
        supervisor.execute(
            plugin_id="sample.plugin", version="1.0.0",
            package_root=tmp_path, entrypoint="main.py", payload=payload,
        )


def test_supervisor_rejects_non_finite_json_numbers(tmp_path):
    (tmp_path / "main.py").write_text("# placeholder\\n")
    supervisor = PluginProcessSupervisor(
        [sys.executable, "-c", "print('{}')"],
        enforcement_verifier=lambda argv: True,
    )
    with pytest.raises(SandboxExecutionError, match="strict JSON"):
        supervisor.execute(
            plugin_id="sample.plugin", version="1.0.0",
            package_root=tmp_path, entrypoint="main.py", payload={"value": float("nan")},
        )

