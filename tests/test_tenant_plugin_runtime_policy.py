from unittest.mock import Mock

import pytest

from worldcore.plugins.sandbox import SandboxUnavailableError, SandboxResult
from worldcore.plugins.tenant_runtime_policy import TenantPluginRuntimePolicy


class Metadata:
    def __init__(self, declaration=None):
        self.declaration = declaration

    def get(self, tenant_id, plugin_id):
        return self.declaration if tenant_id == "tenant-a" and plugin_id == "reporter" else None


class Packages:
    def list_versions(self, tenant_id, plugin_id):
        if tenant_id == "tenant-a" and plugin_id == "reporter":
            return [{"version": "1.2.0"}]
        return []

    def health(self, tenant_id, plugin_id, version):
        return {"healthy": tenant_id == "tenant-a" and version == "1.2.0"}

    def verify_for_runtime(self, tenant_id, plugin_id, version):
        return {"verified": tenant_id == "tenant-a" and plugin_id == "reporter" and version == "1.2.0"}


def declaration(grants=("reports.read",)):
    return {
        "permissions": ["reports.read", "reports.write"],
        "granted_permissions": list(grants),
    }


class AllowFreeCoreFeature:
    def require_access(self, feature_id):
        assert feature_id == "execution.hosted_runtime"


def policy(grants=("reports.read",), enabled=True):
    supervisor = Mock()
    supervisor.enabled = enabled
    supervisor.execute.return_value = SandboxResult("reporter", 0, {"ok": True})
    return TenantPluginRuntimePolicy(
        Metadata(declaration(grants)),
        Packages(),
        supervisor,
        free_core_policy=AllowFreeCoreFeature(),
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
            permission="reports.read", package_root="/tmp/plugin",
            entrypoint="main.py", payload={},
        )
    supervisor.execute.assert_not_called()


def test_tenant_runtime_passes_tenant_context_to_sandbox():
    gate, supervisor = policy()
    result = gate.execute(
        tenant_id="tenant-a", plugin_id="reporter", version="1.2.0",
        permission="reports.read", package_root="/tmp/plugin",
        entrypoint="main.py", payload={"period": "month"},
    )
    assert result.output == {"ok": True}
    assert supervisor.execute.call_args.kwargs["payload"] == {
        "tenant_id": "tenant-a", "input": {"period": "month"}
    }


def test_application_wires_tenant_runtime_gate_without_enabling_execution(tmp_path):
    from worldcore.app import create_app
    from worldcore.plugins.tenant_runtime_policy import TenantPluginRuntimePolicy

    app = create_app(tmp_path / "runtime-gate-api.sqlite3")
    assert isinstance(app.state.tenant_plugin_runtime_policy, TenantPluginRuntimePolicy)
    assert app.state.tenant_plugin_runtime_policy.supervisor is app.state.plugin_process_supervisor
    assert app.state.tenant_plugin_runtime_policy.free_core_policy is app.state.free_core_policy


def test_free_core_denies_tenant_plugin_runtime_before_metadata_or_process_execution():
    supervisor = Mock()
    supervisor.enabled = True
    gate = TenantPluginRuntimePolicy(Metadata(declaration()), Packages(), supervisor)
    with pytest.raises(PermissionError, match="not included in Free Core"):
        gate.execute(
            tenant_id="tenant-a", plugin_id="reporter", version="1.2.0",
            permission="reports.read", package_root="/tmp/plugin",
            entrypoint="main.py", payload={},
        )
    supervisor.execute.assert_not_called()


class PackagesWithoutRuntimeVerification(Packages):
    verify_for_runtime = None


def test_tenant_runtime_fails_closed_when_integrity_verifier_is_missing():
    supervisor = Mock()
    supervisor.enabled = True
    gate = TenantPluginRuntimePolicy(
        Metadata(declaration()),
        PackagesWithoutRuntimeVerification(),
        supervisor,
        free_core_policy=AllowFreeCoreFeature(),
    )
    with pytest.raises(PermissionError, match="does not support integrity verification"):
        gate.authorize(
            tenant_id="tenant-a", plugin_id="reporter", version="1.2.0",
            permission="reports.read",
        )
    supervisor.execute.assert_not_called()


def test_tenant_runtime_denies_failed_integrity_verification():
    class TamperedPackages(Packages):
        def verify_for_runtime(self, tenant_id, plugin_id, version):
            return {"verified": False}

    supervisor = Mock()
    supervisor.enabled = True
    gate = TenantPluginRuntimePolicy(
        Metadata(declaration()),
        TamperedPackages(),
        supervisor,
        free_core_policy=AllowFreeCoreFeature(),
    )
    with pytest.raises(PermissionError, match="integrity verification did not succeed"):
        gate.authorize(
            tenant_id="tenant-a", plugin_id="reporter", version="1.2.0",
            permission="reports.read",
        )
    supervisor.execute.assert_not_called()


def test_application_can_require_signed_plugin_packages(tmp_path, monkeypatch):
    from worldcore.app import create_app

    monkeypatch.setenv("WORLDCORE_PLUGIN_SIGNATURE_REQUIRED", "true")
    app = create_app(tmp_path / "signature-required.sqlite3")
    assert app.state.plugin_signature_required is True
    assert app.state.tenant_plugin_packages.signature_required is True
    assert app.state.tenant_plugin_packages.trust_registry is app.state.plugin_publisher_trust


def test_application_rejects_invalid_plugin_signature_setting(tmp_path, monkeypatch):
    from worldcore.app import create_app

    monkeypatch.setenv("WORLDCORE_PLUGIN_SIGNATURE_REQUIRED", "sometimes")
    with pytest.raises(ValueError, match="must be a boolean value"):
        create_app(tmp_path / "invalid-signature-setting.sqlite3")
