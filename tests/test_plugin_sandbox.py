import sys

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


def test_supervisor_stops_process_when_output_exceeds_limit(tmp_path):
    (tmp_path / "main.py").write_text("# placeholder\\n")
    supervisor = PluginProcessSupervisor(
        [sys.executable, "-c", "import sys; sys.stdout.write('x' * 1000000)"],
        max_output_bytes=1024,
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
    supervisor = PluginProcessSupervisor(launcher, timeout_seconds=2)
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



def test_supervisor_rejects_non_finite_timeout_and_invalid_byte_limits():
    for value in (float("nan"), float("inf"), float("-inf")):
        with pytest.raises(ValueError, match="finite"):
            PluginProcessSupervisor(timeout_seconds=value)
    for value in (1.5, True, 0, -1):
        with pytest.raises(ValueError):
            PluginProcessSupervisor(max_output_bytes=value)
        with pytest.raises(ValueError):
            PluginProcessSupervisor(max_input_bytes=value)


def test_supervisor_rejects_non_finite_json_request(tmp_path):
    (tmp_path / "main.py").write_text("# placeholder\\n")
    supervisor = PluginProcessSupervisor([sys.executable, "-c", "print('{}')"])
    with pytest.raises(SandboxExecutionError, match="strict JSON"):
        supervisor.execute(
            plugin_id="sample.plugin",
            version="1.0.0",
            package_root=tmp_path,
            entrypoint="main.py",
            payload={"value": float("nan")},
        )


def test_supervisor_rejects_non_finite_json_response(tmp_path):
    (tmp_path / "main.py").write_text("# placeholder\\n")
    supervisor = PluginProcessSupervisor(
        [sys.executable, "-c", "print('{\"value\": NaN}')"]
    )
    with pytest.raises(SandboxExecutionError, match="invalid JSON"):
        supervisor.execute(
            plugin_id="sample.plugin",
            version="1.0.0",
            package_root=tmp_path,
            entrypoint="main.py",
            payload={},
        )
