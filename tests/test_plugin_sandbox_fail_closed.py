import pytest

from worldcore.plugins.sandbox import (
    PluginProcessSupervisor,
    SandboxUnavailableError,
)


def test_environment_launcher_alone_never_enables_plugin_execution(monkeypatch):
    monkeypatch.setenv(
        "WORLDCORE_PLUGIN_SANDBOX_LAUNCHER",
        '["/usr/bin/example-sandbox"]',
    )
    supervisor = PluginProcessSupervisor.from_environment()

    assert supervisor.enabled is False
    with pytest.raises(SandboxUnavailableError, match="enforcement has not been verified"):
        supervisor.execute(
            plugin_id="untrusted",
            version="1",
            package_root=".",
            entrypoint="plugin.py",
            payload={},
        )


def test_plugin_execution_fails_closed_when_host_verifier_rejects_launcher():
    supervisor = PluginProcessSupervisor(
        ["/usr/bin/example-sandbox"],
        enforcement_verifier=lambda argv: False,
    )

    assert supervisor.enabled is False
    with pytest.raises(SandboxUnavailableError, match="enforcement has not been verified"):
        supervisor.execute(
            plugin_id="untrusted",
            version="1",
            package_root=".",
            entrypoint="plugin.py",
            payload={},
        )


def test_plugin_execution_fails_closed_when_host_verifier_errors():
    def broken_verifier(argv):
        raise OSError("host isolation probe failed")

    supervisor = PluginProcessSupervisor(
        ["/usr/bin/example-sandbox"],
        enforcement_verifier=broken_verifier,
    )

    assert supervisor.enabled is False
    with pytest.raises(SandboxUnavailableError, match="verification failed"):
        supervisor.execute(
            plugin_id="untrusted",
            version="1",
            package_root=".",
            entrypoint="plugin.py",
            payload={},
        )


@pytest.mark.parametrize("timeout", [True, float("nan"), float("inf"), float("-inf"), 0])
def test_sandbox_rejects_non_finite_or_invalid_timeout(timeout):
    with pytest.raises(ValueError, match="finite positive number"):
        PluginProcessSupervisor(timeout_seconds=timeout)


@pytest.mark.parametrize("limit_name", ["max_output_bytes", "max_input_bytes"])
@pytest.mark.parametrize("limit", [True, 0, -1, 1.5])
def test_sandbox_rejects_non_integer_or_non_positive_byte_limits(
    limit_name, limit
):
    with pytest.raises(ValueError, match="positive integer"):
        PluginProcessSupervisor(**{limit_name: limit})
