import os
import sys
import time
import threading

import pytest

from worldcore.plugins.sandbox import (
    PluginProcessSupervisor,
    SandboxExecutionCancelled,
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
    supervisor = PluginProcessSupervisor(launcher)
    result = supervisor.execute(
        plugin_id="sample.plugin",
        version="1.0.0",
        package_root=tmp_path,
        entrypoint="main.py",
        payload={"value": 7},
    )
    assert result.output == {"protocol": "worldcore.plugin.v1", "plugin": "sample.plugin"}


def test_supervisor_rejects_path_traversal(tmp_path):
    supervisor = PluginProcessSupervisor([sys.executable, "-c", "print('{}')"])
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
    )
    with pytest.raises(SandboxExecutionError, match="time limit"):
        supervisor.execute(
            plugin_id="sample.plugin",
            version="1.0.0",
            package_root=tmp_path,
            entrypoint="main.py",
            payload={},
        )


def test_supervisor_rejects_oversized_request_before_launch(tmp_path):
    (tmp_path / "main.py").write_text("# placeholder\\n")
    supervisor = PluginProcessSupervisor(
        [sys.executable, "-c", "print('{}')"], max_input_bytes=32
    )
    with pytest.raises(SandboxExecutionError, match="input limit"):
        supervisor.execute(
            plugin_id="sample.plugin",
            version="1.0.0",
            package_root=tmp_path,
            entrypoint="main.py",
            payload={"large": "x" * 100},
        )


def test_supervisor_rejects_non_finite_payload(tmp_path):
    (tmp_path / "main.py").write_text("# placeholder\\n")
    supervisor = PluginProcessSupervisor([sys.executable, "-c", "print('{}')"])
    with pytest.raises(ValueError, match="finite JSON"):
        supervisor.execute(
            plugin_id="sample.plugin",
            version="1.0.0",
            package_root=tmp_path,
            entrypoint="main.py",
            payload={"bad": float("nan")},
        )


@pytest.mark.parametrize("stream", ["stdout", "stderr"])
def test_supervisor_terminates_process_when_output_limit_is_exceeded(tmp_path, stream):
    (tmp_path / "main.py").write_text("# placeholder\\n")
    code = (
        "import sys; "
        + ("sys.stdout" if stream == "stdout" else "sys.stderr")
        + ".write('x' * 1000000); "
        + ("sys.stdout" if stream == "stdout" else "sys.stderr")
        + ".flush()"
    )
    supervisor = PluginProcessSupervisor(
        [sys.executable, "-c", code], max_output_bytes=1024, timeout_seconds=3
    )
    with pytest.raises(SandboxExecutionError, match="output exceeded"):
        supervisor.execute(
            plugin_id="sample.plugin",
            version="1.0.0",
            package_root=tmp_path,
            entrypoint="main.py",
            payload={},
        )



def test_supervisor_kills_descendant_that_keeps_output_pipes_open(tmp_path):
    if os.name != "posix":
        pytest.skip("process-group cleanup is POSIX-specific")
    (tmp_path / "main.py").write_text("# placeholder\\n")
    code = (
        "import subprocess,sys; "
        "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(5)']); "
        "print('{}')"
    )
    supervisor = PluginProcessSupervisor(
        [sys.executable, "-c", code], timeout_seconds=2, max_output_bytes=1024
    )
    started = time.monotonic()
    with pytest.raises(SandboxExecutionError, match="descendants kept output pipes open"):
        supervisor.execute(
            plugin_id="sample.plugin",
            version="1.0.0",
            package_root=tmp_path,
            entrypoint="main.py",
            payload={},
        )
    assert time.monotonic() - started < 2



@pytest.mark.parametrize(
    "kwargs",
    [
        {"timeout_seconds": float("nan")},
        {"timeout_seconds": float("inf")},
        {"timeout_seconds": True},
        {"timeout_seconds": 0},
        {"max_output_bytes": True},
        {"max_input_bytes": 1.5},
        {"max_output_bytes": 0},
        {"launcher": "python -c pass"},
        {"launcher": ["python", ""]},
        {"launcher": []},
    ],
)
def test_supervisor_rejects_invalid_configuration(kwargs):
    with pytest.raises(ValueError):
        PluginProcessSupervisor(**kwargs)



def test_supervisor_timeout_cleanup_is_bounded_with_descendant(tmp_path):
    if os.name != "posix":
        pytest.skip("process-group cleanup is POSIX-specific")
    (tmp_path / "main.py").write_text("# placeholder\\n")
    code = (
        "import subprocess,sys,time; "
        "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(5)']); "
        "time.sleep(5)"
    )
    supervisor = PluginProcessSupervisor(
        [sys.executable, "-c", code], timeout_seconds=0.1, max_output_bytes=1024
    )
    started = time.monotonic()
    with pytest.raises(SandboxExecutionError, match="time limit"):
        supervisor.execute(
            plugin_id="sample.plugin",
            version="1.0.0",
            package_root=tmp_path,
            entrypoint="main.py",
            payload={},
        )
    assert time.monotonic() - started < 2



def test_supervisor_can_cancel_active_execution(tmp_path):
    (tmp_path / "main.py").write_text("# placeholder\\n")
    supervisor = PluginProcessSupervisor(
        [sys.executable, "-c", "import time; time.sleep(5)"],
        timeout_seconds=4,
    )
    errors = []

    def run():
        try:
            supervisor.execute(
                plugin_id="sample.plugin",
                version="1.0.0",
                package_root=tmp_path,
                entrypoint="main.py",
                payload={},
                execution_id="cancel-me",
            )
        except Exception as exc:
            errors.append(exc)

    worker = threading.Thread(target=run)
    worker.start()
    deadline = time.monotonic() + 2
    cancelled = False
    while time.monotonic() < deadline and worker.is_alive():
        cancelled = supervisor.cancel("cancel-me")
        if cancelled:
            break
        time.sleep(0.01)
    worker.join(timeout=2)
    assert cancelled is True
    assert not worker.is_alive()
    assert len(errors) == 1
    assert isinstance(errors[0], SandboxExecutionCancelled)



def test_supervisor_cancel_rejects_empty_execution_id(tmp_path):
    supervisor = PluginProcessSupervisor([sys.executable, "-c", "print('{}')"])
    with pytest.raises(ValueError, match="execution_id"):
        supervisor.cancel("")


def test_supervisor_cancel_returns_false_for_unknown_execution(tmp_path):
    supervisor = PluginProcessSupervisor([sys.executable, "-c", "print('{}')"])
    assert supervisor.cancel("not-running") is False


def test_supervisor_clears_execution_id_after_process_failure(tmp_path):
    (tmp_path / "main.py").write_text("# placeholder\\n")
    supervisor = PluginProcessSupervisor(
        [sys.executable, "-c", "raise SystemExit(7)"]
    )
    for _ in range(2):
        with pytest.raises(SandboxExecutionError, match="exit code 7"):
            supervisor.execute(
                plugin_id="sample.plugin",
                version="1.0.0",
                package_root=tmp_path,
                entrypoint="main.py",
                payload={},
                execution_id="reusable-execution",
            )


def test_supervisor_unregisters_execution_after_success(tmp_path):
    (tmp_path / "main.py").write_text("# placeholder\\n")
    supervisor = PluginProcessSupervisor([sys.executable, "-c", "print('{}')"])
    result = supervisor.execute(
        plugin_id="sample.plugin",
        version="1.0.0",
        package_root=tmp_path,
        entrypoint="main.py",
        payload={},
        execution_id="completed-execution",
    )
    assert result.output == {}
    assert supervisor.cancel("completed-execution") is False



def test_supervisor_preserves_cancellation_during_process_startup(tmp_path, monkeypatch):
    (tmp_path / "main.py").write_text("# placeholder\\n")
    import subprocess

    original_popen = subprocess.Popen
    startup_entered = threading.Event()
    allow_startup = threading.Event()

    def delayed_popen(*args, **kwargs):
        startup_entered.set()
        assert allow_startup.wait(timeout=2)
        return original_popen(*args, **kwargs)

    monkeypatch.setattr("worldcore.plugins.sandbox.subprocess.Popen", delayed_popen)
    supervisor = PluginProcessSupervisor(
        [sys.executable, "-c", "import time; time.sleep(5)"], timeout_seconds=4
    )
    errors = []

    def run():
        try:
            supervisor.execute(
                plugin_id="sample.plugin",
                version="1.0.0",
                package_root=tmp_path,
                entrypoint="main.py",
                payload={},
                execution_id="cancel-during-startup",
            )
        except Exception as exc:
            errors.append(exc)

    worker = threading.Thread(target=run)
    worker.start()
    assert startup_entered.wait(timeout=2)
    assert supervisor.cancel("cancel-during-startup") is True
    allow_startup.set()
    worker.join(timeout=2)

    assert not worker.is_alive()
    assert len(errors) == 1
    assert isinstance(errors[0], SandboxExecutionCancelled)
    assert supervisor.cancel("cancel-during-startup") is False


def test_supervisor_rejects_duplicate_execution_id_while_starting(tmp_path, monkeypatch):
    (tmp_path / "main.py").write_text("# placeholder\\n")
    import subprocess

    original_popen = subprocess.Popen
    startup_entered = threading.Event()
    allow_startup = threading.Event()

    def delayed_popen(*args, **kwargs):
        startup_entered.set()
        assert allow_startup.wait(timeout=2)
        return original_popen(*args, **kwargs)

    monkeypatch.setattr("worldcore.plugins.sandbox.subprocess.Popen", delayed_popen)
    supervisor = PluginProcessSupervisor(
        [sys.executable, "-c", "import time; time.sleep(0.1)"], timeout_seconds=3
    )
    errors = []

    def run():
        try:
            supervisor.execute(
                plugin_id="sample.plugin", version="1.0.0",
                package_root=tmp_path, entrypoint="main.py", payload={},
                execution_id="same-starting-id",
            )
        except Exception as exc:
            errors.append(exc)

    worker = threading.Thread(target=run)
    worker.start()
    assert startup_entered.wait(timeout=2)
    with pytest.raises(SandboxExecutionError, match="already has an active process"):
        supervisor.execute(
            plugin_id="sample.plugin", version="1.0.0",
            package_root=tmp_path, entrypoint="main.py", payload={},
            execution_id="same-starting-id",
        )
    allow_startup.set()
    worker.join(timeout=3)
    assert not worker.is_alive()
    assert errors == []


def test_startup_cancellation_cleans_registration_when_group_termination_fails(tmp_path, monkeypatch):
    (tmp_path / "main.py").write_text("# placeholder\\n")
    import subprocess

    original_popen = subprocess.Popen
    startup_entered = threading.Event()
    allow_startup = threading.Event()

    def delayed_popen(*args, **kwargs):
        startup_entered.set()
        assert allow_startup.wait(timeout=2)
        return original_popen(*args, **kwargs)

    def fail_group_termination(_process):
        raise OSError("process-group signal denied")

    supervisor = PluginProcessSupervisor(
        [sys.executable, "-c", "import time; time.sleep(5)"], timeout_seconds=3
    )
    errors = []
    with monkeypatch.context() as patch:
        patch.setattr("worldcore.plugins.sandbox.subprocess.Popen", delayed_popen)
        patch.setattr(supervisor, "_terminate_process", fail_group_termination)

        def run():
            try:
                supervisor.execute(
                    plugin_id="sample.plugin", version="1.0.0",
                    package_root=tmp_path, entrypoint="main.py", payload={},
                    execution_id="startup-cleanup",
                )
            except Exception as exc:
                errors.append(exc)

        worker = threading.Thread(target=run)
        worker.start()
        assert startup_entered.wait(timeout=2)
        assert supervisor.cancel("startup-cleanup") is True
        allow_startup.set()
        worker.join(timeout=3)
        assert not worker.is_alive()

    assert len(errors) == 1
    assert isinstance(errors[0], SandboxExecutionError)
    assert "full process boundary" in str(errors[0])
    assert supervisor.cancel("startup-cleanup") is False
    supervisor._launcher = (sys.executable, "-c", "print('{}')")
    result = supervisor.execute(
        plugin_id="sample.plugin", version="1.0.0",
        package_root=tmp_path, entrypoint="main.py", payload={},
        execution_id="startup-cleanup",
    )
    assert result.output == {}


def test_cgroup_enforcement_requires_execution_id(tmp_path):
    from worldcore.kernel.cgroup_v2 import CgroupV2Limits, CgroupV2Manager
    from worldcore.plugins.sandbox import PluginProcessSupervisor

    if not sys.platform.startswith("linux"):
        pytest.skip("cgroup v2 is Linux-only")
    (tmp_path / "cgroup.controllers").write_text("cpu memory pids")
    manager = CgroupV2Manager(tmp_path)
    supervisor = PluginProcessSupervisor(
        [sys.executable, "-c", "print('{}')", "{cgroup_path}"],
        cgroup_manager=manager,
        cgroup_limits=CgroupV2Limits(),
    )
    (tmp_path / "main.py").write_text("# placeholder")
    with pytest.raises(ValueError, match="execution_id"):
        supervisor.execute(
            plugin_id="sample.plugin", version="1.0.0",
            package_root=tmp_path, entrypoint="main.py", payload={},
        )


def test_cgroup_enforcement_creates_and_removes_execution_group(tmp_path, monkeypatch):
    from worldcore.kernel.cgroup_v2 import CgroupV2Limits, CgroupV2Manager
    from worldcore.plugins.sandbox import PluginProcessSupervisor

    if not sys.platform.startswith("linux"):
        pytest.skip("cgroup v2 is Linux-only")
    (tmp_path / "cgroup.controllers").write_text("cpu memory pids")
    manager = CgroupV2Manager(tmp_path)
    group = tmp_path / "worldcore-test-group"
    calls = []
    def create(execution_id, limits):
        calls.append(("create", execution_id, limits))
        return group
    def remove(path):
        calls.append(("remove", path))
    monkeypatch.setattr(manager, "create", create)
    monkeypatch.setattr(manager, "remove", remove)
    supervisor = PluginProcessSupervisor(
        [sys.executable, "-c", "print('{}')", "{cgroup_path}"],
        cgroup_manager=manager,
        cgroup_limits=CgroupV2Limits(),
    )
    (tmp_path / "main.py").write_text("# placeholder")
    result = supervisor.execute(
        plugin_id="sample.plugin", version="1.0.0",
        package_root=tmp_path, entrypoint="main.py", payload={},
        execution_id="cgroup-execution",
    )
    assert result.output == {}
    assert calls[0][0:2] == ("create", "cgroup-execution")
    assert calls[-1] == ("remove", group)


def test_cgroup_enforcement_requires_launcher_placeholder():
    from worldcore.kernel.cgroup_v2 import CgroupV2Limits, CgroupV2Manager
    if not sys.platform.startswith("linux"):
        pytest.skip("cgroup v2 is Linux-only")
    import tempfile
    with tempfile.TemporaryDirectory() as directory:
        root = __import__("pathlib").Path(directory)
        (root / "cgroup.controllers").write_text("cpu memory pids")
        manager = CgroupV2Manager(root)
        with pytest.raises(ValueError, match="placeholder"):
            PluginProcessSupervisor(
                [sys.executable, "-c", "print('{}')"],
                cgroup_manager=manager,
                cgroup_limits=CgroupV2Limits(),
            )


def test_cgroup_enforcement_cleans_group_when_process_start_fails(tmp_path, monkeypatch):
    from worldcore.kernel.cgroup_v2 import CgroupV2Limits, CgroupV2Manager
    import subprocess

    if not sys.platform.startswith("linux"):
        pytest.skip("cgroup v2 is Linux-only")
    (tmp_path / "cgroup.controllers").write_text("cpu memory pids")
    manager = CgroupV2Manager(tmp_path)
    group = tmp_path / "worldcore-failed-start"
    calls = []
    monkeypatch.setattr(manager, "create", lambda execution_id, limits: group)
    monkeypatch.setattr(manager, "remove", lambda path: calls.append(path))
    monkeypatch.setattr(
        "worldcore.plugins.sandbox.subprocess.Popen",
        lambda *args, **kwargs: (_ for _ in ()).throw(OSError("launch denied")),
    )
    supervisor = PluginProcessSupervisor(
        [sys.executable, "-c", "print('{}')", "{cgroup_path}"],
        cgroup_manager=manager,
        cgroup_limits=CgroupV2Limits(),
    )
    (tmp_path / "main.py").write_text("# placeholder")
    with pytest.raises(OSError, match="launch denied"):
        supervisor.execute(
            plugin_id="sample.plugin", version="1.0.0",
            package_root=tmp_path, entrypoint="main.py", payload={},
            execution_id="failed-cgroup-start",
        )
    assert calls == [group]
    assert supervisor.cancel("failed-cgroup-start") is False


def test_cgroup_cleanup_failure_is_reported_after_process_exit(tmp_path, monkeypatch):
    from worldcore.kernel.cgroup_v2 import CgroupV2Limits, CgroupV2Manager

    if not sys.platform.startswith("linux"):
        pytest.skip("cgroup v2 is Linux-only")
    (tmp_path / "cgroup.controllers").write_text("cpu memory pids")
    manager = CgroupV2Manager(tmp_path)
    group = tmp_path / "worldcore-cleanup-failure"
    monkeypatch.setattr(manager, "create", lambda execution_id, limits: group)
    def fail_remove(_path):
        raise RuntimeError("group remains populated")
    monkeypatch.setattr(manager, "remove", fail_remove)
    supervisor = PluginProcessSupervisor(
        [sys.executable, "-c", "print('{}')", "{cgroup_path}"],
        cgroup_manager=manager,
        cgroup_limits=CgroupV2Limits(),
    )
    (tmp_path / "main.py").write_text("# placeholder")
    with pytest.raises(SandboxExecutionError, match="could not be removed"):
        supervisor.execute(
            plugin_id="sample.plugin", version="1.0.0",
            package_root=tmp_path, entrypoint="main.py", payload={},
            execution_id="cgroup-cleanup-failure",
        )


def test_trust_gate_selects_profile_and_passes_decision_to_launcher(tmp_path):
    import json
    from worldcore.kernel.execution_trust_gate import ExecutionContext, ExecutionTrustGate

    (tmp_path / "main.py").write_text("# package entrypoint\n")
    digest = PluginProcessSupervisor._package_sha256(tmp_path)
    launcher = [
        sys.executable, "-c",
        (
            "import json,os,sys; d=json.loads(os.environ['WORLDCORE_EXECUTION_DECISION']); "
            "print(json.dumps({'profile':sys.argv[0],'network':sys.argv[1],"
            "'decision':d['decision_sha256'],"
            "'env_digest':os.environ['WORLDCORE_EXECUTION_DECISION_SHA256']}))"
        ),
        "{isolation_profile}", "{network_mode}",
    ]
    supervisor = PluginProcessSupervisor(
        launcher, execution_trust_gate=ExecutionTrustGate()
    )
    context = ExecutionContext(
        plugin_id="sample.plugin",
        tenant_id="tenant-42",
        artifact_sha256=digest,
        trust_level="untrusted",
        data_classification="public",
    )
    result = supervisor.execute(
        plugin_id="sample.plugin",
        version="1.0.0",
        package_root=tmp_path,
        entrypoint="main.py",
        payload={},
        execution_context=context,
    )

    assert result.output["profile"] == "microvm"
    assert result.output["network"] == "deny"
    assert result.output["decision"] == result.output["env_digest"]


def test_trust_gate_blocks_before_process_launch_when_capability_is_not_allowed(tmp_path):
    from worldcore.kernel.execution_trust_gate import ExecutionContext, ExecutionTrustGate

    (tmp_path / "main.py").write_text("# package entrypoint\n")
    digest = PluginProcessSupervisor._package_sha256(tmp_path)
    supervisor = PluginProcessSupervisor(
        [sys.executable, "-c", "raise SystemExit(0)", "{isolation_profile}", "{network_mode}"],
        execution_trust_gate=ExecutionTrustGate(),
    )
    context = ExecutionContext(
        plugin_id="sample.plugin",
        tenant_id="tenant-42",
        artifact_sha256=digest,
        trust_level="trusted",
        data_classification="public",
        requested_capabilities=("secrets.read",),
    )
    with pytest.raises(SandboxExecutionError, match="capability_not_allowed"):
        supervisor.execute(
            plugin_id="sample.plugin",
            version="1.0.0",
            package_root=tmp_path,
            entrypoint="main.py",
            payload={},
            execution_context=context,
        )


def test_trust_gate_requires_context_and_matching_package_digest(tmp_path):
    from worldcore.kernel.execution_trust_gate import ExecutionContext, ExecutionTrustGate

    (tmp_path / "main.py").write_text("# package entrypoint\n")
    supervisor = PluginProcessSupervisor(
        [sys.executable, "-c", "print('{}')", "{isolation_profile}", "{network_mode}"],
        execution_trust_gate=ExecutionTrustGate(),
    )
    with pytest.raises(SandboxExecutionError, match="requires an ExecutionContext"):
        supervisor.execute(
            plugin_id="sample.plugin", version="1.0.0",
            package_root=tmp_path, entrypoint="main.py", payload={},
        )
    context = ExecutionContext(
        plugin_id="sample.plugin", tenant_id="tenant-42",
        artifact_sha256="a" * 64, trust_level="trusted",
        data_classification="public",
    )
    with pytest.raises(SandboxExecutionError, match="digest does not match"):
        supervisor.execute(
            plugin_id="sample.plugin", version="1.0.0",
            package_root=tmp_path, entrypoint="main.py", payload={},
            execution_context=context,
        )


def test_trust_gate_requires_launcher_profile_and_network_placeholders():
    from worldcore.kernel.execution_trust_gate import ExecutionTrustGate

    with pytest.raises(ValueError, match="isolation_profile"):
        PluginProcessSupervisor(
            [sys.executable, "-c", "print('{}')", "{network_mode}"],
            execution_trust_gate=ExecutionTrustGate(),
        )
