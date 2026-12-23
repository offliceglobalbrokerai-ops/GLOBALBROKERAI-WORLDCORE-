from contextlib import contextmanager
from unittest.mock import Mock

import pytest

from worldcore.plugins.sandbox import SandboxUnavailableError, SandboxResult
from worldcore.plugins.tenant_runtime_policy import TenantPluginRuntimePolicy


class Metadata:
    def __init__(self, declaration=None):
        self.declaration = declaration
        self.last_revoke_actor = None
        self.execution_generation = 0

    def get_execution_generation(self, tenant_id, plugin_id):
        return self.execution_generation

    def is_execution_authorized(self, tenant_id, plugin_id, permission, expected_generation):
        return (
            self.execution_generation == expected_generation
            and permission in self.declaration["granted_permissions"]
        )

    @contextmanager
    def execution_launch_guard(self, tenant_id, plugin_id, permission, expected_generation):
        if self.execution_generation != expected_generation:
            raise PermissionError("plugin launch authorization was revoked or superseded")
        if permission not in self.declaration["granted_permissions"]:
            raise PermissionError("plugin launch authorization was revoked or superseded")
        yield

    def get(self, tenant_id, plugin_id):
        return self.declaration if tenant_id == "tenant-a" and plugin_id == "reporter" else None

    def revoke(self, tenant_id, plugin_id, permission, actor_id):
        self.last_revoke_actor = actor_id
        if tenant_id != "tenant-a" or plugin_id != "reporter":
            raise KeyError("Plugin not found")
        self.declaration["granted_permissions"] = [
            item for item in self.declaration["granted_permissions"] if item != permission
        ]
        self.execution_generation += 1
        return self.declaration


class Packages:
    def get_install_path(self, tenant_id, plugin_id, version):
        return "/trusted/tenant-package/reporter/1.2.0"

    def list_versions(self, tenant_id, plugin_id):
        if tenant_id == "tenant-a" and plugin_id == "reporter":
            return [{"version": "1.2.0"}]
        return []

    def health(self, tenant_id, plugin_id, version):
        return {"healthy": tenant_id == "tenant-a" and version == "1.2.0"}


def declaration(grants=("reports.read",)):
    return {
        "permissions": ["reports.read", "reports.write"],
        "granted_permissions": list(grants),
    }


def policy(grants=("reports.read",), enabled=True):
    supervisor = Mock()
    supervisor.enabled = enabled
    supervisor.execution_generation.return_value = 0
    supervisor.execute.return_value = SandboxResult("reporter", 0, {"ok": True})
    return TenantPluginRuntimePolicy(
        Metadata(declaration(grants)),
        Packages(),
        supervisor,
    ), supervisor


def test_tenant_runtime_authorizes_only_declared_granted_installed_healthy_plugin():
    gate, _ = policy()
    result = gate.authorize(
        tenant_id="tenant-a", plugin_id="reporter", version="1.2.0",
        permission="reports.read",
    )
    assert result.tenant_id == "tenant-a"


def test_tenant_runtime_denies_another_tenant_even_with_same_plugin_id():
    gate, _ = policy()
    with pytest.raises(PermissionError, match="not declared"):
        gate.authorize(
            tenant_id="tenant-b", plugin_id="reporter", version="1.2.0",
            permission="reports.read",
        )


def test_tenant_runtime_denies_undeclared_or_ungranted_permission():
    gate, _ = policy(grants=())
    with pytest.raises(PermissionError, match="not been granted"):
        gate.authorize(
            tenant_id="tenant-a", plugin_id="reporter", version="1.2.0",
            permission="reports.read",
        )
    with pytest.raises(PermissionError, match="not declared"):
        gate.authorize(
            tenant_id="tenant-a", plugin_id="reporter", version="1.2.0",
            permission="system.root",
        )


def test_tenant_runtime_denies_uninstalled_version_and_unhealthy_package():
    gate, _ = policy()
    with pytest.raises(PermissionError, match="not installed"):
        gate.authorize(
            tenant_id="tenant-a", plugin_id="reporter", version="9.9.9",
            permission="reports.read",
        )


def test_tenant_runtime_fails_closed_without_external_sandbox():
    gate, supervisor = policy(enabled=False)
    with pytest.raises(SandboxUnavailableError):
        gate.execute(
            tenant_id="tenant-a", plugin_id="reporter", version="1.2.0",
            permission="reports.read",
            entrypoint="main.py", payload={},
        )
    supervisor.execute.assert_not_called()


def test_tenant_runtime_passes_tenant_context_to_sandbox():
    gate, supervisor = policy()
    result = gate.execute(
        tenant_id="tenant-a", plugin_id="reporter", version="1.2.0",
        permission="reports.read",
        entrypoint="main.py", payload={"period": "month"},
    )
    assert result.output == {"ok": True}
    assert supervisor.execute.call_args.kwargs["payload"] == {
        "tenant_id": "tenant-a", "input": {"period": "month"}
    }
    assert supervisor.execute.call_args.kwargs["package_root"] == (
        "/trusted/tenant-package/reporter/1.2.0"
    )
    assert supervisor.execute.call_args.kwargs["expected_generation"] == 0
    supervisor.execution_generation.assert_called_once_with("tenant-a", "reporter")


def test_application_wires_tenant_runtime_gate_without_enabling_execution(tmp_path):
    from worldcore.app import create_app
    from worldcore.plugins.tenant_runtime_policy import TenantPluginRuntimePolicy

    app = create_app(tmp_path / "runtime-gate-api.sqlite3")
    assert isinstance(app.state.tenant_plugin_runtime_policy, TenantPluginRuntimePolicy)
    assert app.state.tenant_plugin_runtime_policy.supervisor is app.state.plugin_process_supervisor


@pytest.mark.parametrize(
    "malformed",
    [
        [],
        {"permissions": None, "granted_permissions": []},
        {"permissions": ["reports.read"], "granted_permissions": None},
        {"permissions": [["reports.read"]], "granted_permissions": []},
        {"permissions": ["reports.read"], "granted_permissions": [{}]},
    ],
)
def test_runtime_denies_malformed_plugin_permission_metadata(malformed):
    supervisor = Mock()
    supervisor.enabled = True
    metadata = Mock()
    metadata.get.return_value = malformed
    gate = TenantPluginRuntimePolicy(metadata, Packages(), supervisor)
    with pytest.raises(PermissionError, match="malformed"):
        gate.authorize(
            tenant_id="tenant-a", plugin_id="reporter", version="1.2.0",
            permission="reports.read",
        )
    supervisor.execute.assert_not_called()


@pytest.mark.parametrize("installed", [None, {}, ["1.2.0"], [None], [{"version": []}]])
def test_runtime_denies_malformed_installed_package_metadata(installed):
    supervisor = Mock()
    supervisor.enabled = True
    packages = Mock()
    packages.list_versions.return_value = installed
    metadata = Mock()
    metadata.get.return_value = declaration()
    gate = TenantPluginRuntimePolicy(metadata, packages, supervisor)
    with pytest.raises(PermissionError, match="malformed"):
        gate.authorize(
            tenant_id="tenant-a", plugin_id="reporter", version="1.2.0",
            permission="reports.read",
        )


def test_runtime_denies_non_object_package_health():
    supervisor = Mock()
    supervisor.enabled = True
    packages = Mock()
    packages.list_versions.return_value = [{"version": "1.2.0"}]
    packages.health.return_value = ["healthy"]
    metadata = Mock()
    metadata.get.return_value = declaration()
    gate = TenantPluginRuntimePolicy(metadata, packages, supervisor)
    with pytest.raises(PermissionError, match="health"):
        gate.authorize(
            tenant_id="tenant-a", plugin_id="reporter", version="1.2.0",
            permission="reports.read",
        )


def test_runtime_denies_untrusted_package_path_before_supervisor_execution():
    gate, supervisor = policy()
    gate.package_store.get_install_path = Mock(
        side_effect=PermissionError("installed package path does not match tenant package identity")
    )
    with pytest.raises(PermissionError, match="does not match"):
        gate.execute(
            tenant_id="tenant-a", plugin_id="reporter", version="1.2.0",
            permission="reports.read", entrypoint="main.py", payload={},
        )
    supervisor.execute.assert_not_called()


def test_runtime_policy_forwards_tenant_plugin_termination():
    gate, supervisor = policy()
    supervisor.terminate_plugin.return_value = 2

    assert gate.terminate_plugin(tenant_id="tenant-a", plugin_id="reporter") == 2
    supervisor.terminate_plugin.assert_called_once_with("tenant-a", "reporter")


def test_runtime_permission_revoke_persists_then_terminates_plugin():
    gate, supervisor = policy()
    supervisor.terminate_plugin.return_value = 1

    updated = gate.revoke_permission(
        tenant_id="tenant-a",
        plugin_id="reporter",
        permission="reports.read",
        actor_id="admin-a",
    )

    assert updated["granted_permissions"] == []
    supervisor.terminate_plugin.assert_called_once_with("tenant-a", "reporter")
    with pytest.raises(PermissionError, match="not been granted"):
        gate.authorize(
            tenant_id="tenant-a",
            plugin_id="reporter",
            version="1.2.0",
            permission="reports.read",
        )


def test_runtime_permission_revoke_uses_authenticated_actor_for_audit():
    gate, _ = policy()
    gate.revoke_permission(
        tenant_id="tenant-a",
        plugin_id="reporter",
        permission="reports.read",
        actor_id="authenticated-admin",
    )
    assert gate.metadata_store.declaration["granted_permissions"] == []
    assert gate.metadata_store.last_revoke_actor == "authenticated-admin"



def test_runtime_rejects_authorization_invalidated_by_other_process():
    gate, supervisor = policy()
    gate.package_store.get_install_path = Mock(
        side_effect=lambda *args: (
            setattr(gate.metadata_store, "execution_generation", 1)
            or "/trusted/tenant-package/reporter/1.2.0"
        )
    )

    with pytest.raises(PermissionError, match="concurrent revoke"):
        gate.execute(
            tenant_id="tenant-a", plugin_id="reporter", version="1.2.0",
            permission="reports.read", entrypoint="main.py", payload={},
        )
    supervisor.execute.assert_not_called()



def test_runtime_persists_process_identity_only_for_process_lifetime(tmp_path):
    import os
    import sys

    from worldcore.plugins.sandbox import (
        PluginProcessSupervisor,
        linux_process_identity,
    )
    from worldcore.plugins.tenant_store import TenantPluginStore

    if linux_process_identity(os.getpid()) is None:
        pytest.skip("requires Linux /proc and machine identity")

    package_root = tmp_path / "package"
    package_root.mkdir()
    (package_root / "main.py").write_text("# entrypoint\n")
    metadata = TenantPluginStore(tmp_path / "plugins.sqlite")
    metadata.register(
        "tenant-a", "reporter", "1.2.0", "Reporter", ["reports.read"], "owner-a"
    )
    metadata.grant("tenant-a", "reporter", "reports.read", "admin-a")

    class LocalPackages:
        def get_install_path(self, tenant_id, plugin_id, version):
            return str(package_root)

        def list_versions(self, tenant_id, plugin_id):
            return [{"version": "1.2.0"}]

        def health(self, tenant_id, plugin_id, version):
            return {"healthy": True}

    supervisor = PluginProcessSupervisor(
        [
            sys.executable, "-c",
            "import json; print(json.dumps({'ok': True}))",
        ],
        enforcement_verifier=lambda argv: True,
    )
    gate = TenantPluginRuntimePolicy(metadata, LocalPackages(), supervisor)
    result = gate.execute(
        tenant_id="tenant-a", plugin_id="reporter", version="1.2.0",
        permission="reports.read", entrypoint="main.py", payload={},
    )
    assert result.output == {"ok": True}
    current = linux_process_identity(os.getpid())
    assert metadata.list_host_executions(str(current["machine_id"])) == []
