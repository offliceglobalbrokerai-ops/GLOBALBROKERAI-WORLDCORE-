from worldcore.plugins.tenant_store import TenantPluginStore
import pytest


def test_tenant_plugins_and_grants_are_isolated(tmp_path):
    store = TenantPluginStore(tmp_path / "plugins.sqlite")
    store.register("org-a", "crm.connector", "1.0.0", "CRM connector", ["crm.read", "crm.write"], "user-a")
    store.register("org-b", "crm.connector", "2.0.0", "Other CRM connector", ["crm.read"], "user-b")
    store.grant("org-a", "crm.connector", "crm.write", "user-a")
    assert store.get("org-a", "crm.connector")["granted_permissions"] == ["crm.write"]
    assert store.get("org-b", "crm.connector")["granted_permissions"] == []
    assert store.list_plugins("org-a")[0]["version"] == "1.0.0"
    assert store.list_plugins("org-b")[0]["version"] == "2.0.0"


def test_tenant_plugin_grants_require_declared_capability(tmp_path):
    store = TenantPluginStore(tmp_path / "plugins.sqlite")
    store.register("org-a", "report.export", "1.0.0", "Export", ["reports.read"], "user-a")
    with pytest.raises(ValueError):
        store.grant("org-a", "report.export", "admin.root", "user-a")
    with pytest.raises(KeyError):
        store.grant("org-b", "report.export", "reports.read", "user-b")


def test_tenant_plugin_audit_and_delete_are_scoped(tmp_path):
    store = TenantPluginStore(tmp_path / "plugins.sqlite")
    store.register("org-a", "billing.view", "1.0.0", "Billing view", ["billing.read"], "user-a")
    store.register("org-b", "billing.view", "1.0.0", "Billing view", ["billing.read"], "user-b")
    store.grant("org-a", "billing.view", "billing.read", "user-a")
    assert len(store.list_audit("org-a")) == 2
    org_b_events = store.list_audit("org-b")
    assert len(org_b_events) == 1
    assert org_b_events[0]["action"] == "registered"
    assert org_b_events[0]["actor_id"] == "user-b"
    store.delete("org-a", "billing.view", "user-a")
    assert store.get("org-a", "billing.view") is None
    assert store.get("org-b", "billing.view") is not None
