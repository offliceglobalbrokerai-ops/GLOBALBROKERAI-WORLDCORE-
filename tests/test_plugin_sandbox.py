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



def test_supervisor_rejects_oversized_protocol_input_before_launch(tmp_path):
    (tmp_path / "main.py").write_text("# placeholder\\n")
    supervisor = PluginProcessSupervisor(
        [sys.executable, "-c", "raise SystemExit(99)"],
        max_input_bytes=256,
    )
    with pytest.raises(ValueError, match="input limit"):
        supervisor.execute(
            plugin_id="sample.plugin",
            version="1.0.0",
            package_root=tmp_path,
            entrypoint="main.py",
            payload={"value": "x" * 1024},
        )
