"""Regression tests for the default OMEGA Plugin Engine service adapter."""

from worldcore.kernel import Kernel, ModuleState
from worldcore.omega import OmegaControlPlane
from worldcore.plugins import PluginManifest


def test_default_plugin_engine_service_implements_omega_lifecycle_contract(tmp_path):
    kernel = Kernel(tmp_path / "omega-plugin-service.sqlite3")
    omega = OmegaControlPlane(kernel)
    service = omega._services["plugin_engine"]

    assert service.get("service.test") is None
    omega.register_plugin(PluginManifest(
        plugin_id="service.test",
        version="1.0.0",
        permissions=("storage.read",),
    ))
    assert service.get("service.test")["state"] == "registered"

    assert omega.enable_module("service.test").state is ModuleState.ENABLED
    assert omega.grant_capability("service.test", "storage.read") is True
    service.require_permission("service.test", "storage.read")
    assert omega.revoke_capability("service.test", "storage.read") is True
    assert not kernel.policy.is_allowed("service.test", "storage.read")
    assert omega.disable_module("service.test").state is ModuleState.DISABLED

    omega.unregister_module("service.test")
    assert service.get("service.test") is None
