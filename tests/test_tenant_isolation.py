"""Tenant context and scoped task persistence tests."""
import pytest
from worldcore.database import TaskStore
from worldcore.organization_access import OrganizationAccessService
from worldcore.organizations import OrganizationStore
from worldcore.tenant_access import TenantAccessService

def setup(path):
    organizations = OrganizationStore(path)
    access = OrganizationAccessService(path, organizations)
    tenants = TenantAccessService(access)
    return organizations, access, tenants

def test_tenant_plugin_store_rejects_missing_actor_on_permission_changes():
    from worldcore.plugins.tenant_store import TenantPluginStore

    store = TenantPluginStore(":memory:")
    store.register("tenant-a", "crm.connector", "1.0.0", "CRM", ["crm.read"], "actor-a")
    with pytest.raises(ValueError, match="tenant_id and actor_id"):
        store.grant("tenant-a", "crm.connector", "crm.read", "")
    with pytest.raises(ValueError, match="tenant_id and actor_id"):
        store.delete("tenant-a", "crm.connector", "")


def test_in_memory_tenant_plugin_store_keeps_tenants_separate():
    from worldcore.plugins.tenant_store import TenantPluginStore

    store = TenantPluginStore(":memory:")
    store.register("tenant-a", "crm.connector", "1.0.0", "CRM", ["crm.read"], "actor-a")
    store.register("tenant-b", "crm.connector", "2.0.0", "CRM", ["crm.write"], "actor-b")
    store.grant("tenant-a", "crm.connector", "crm.read", "actor-a")
    assert store.get("tenant-a", "crm.connector")["version"] == "1.0.0"
    assert store.get("tenant-b", "crm.connector")["version"] == "2.0.0"
    assert store.get("tenant-b", "crm.connector")["granted_permissions"] == []
    assert [item["plugin_id"] for item in store.list_plugins("tenant-a")] == ["crm.connector"]


def test_tenant_task_queries_never_cross_organization(tmp_path):
    path = tmp_path / "tenant.sqlite3"
    orgs, access, tenants = setup(path)
    org_a = access.create("Company A", "user-a")
    org_b = access.create("Company B", "user-b")
    context_a = tenants.resolve(org_a["organization_id"], "user-a", "owner")
    context_b = tenants.resolve(org_b["organization_id"], "user-b", "owner")
    store = TaskStore(path)
    task_a = store.create_task(prompt="private A", provider="local", model="test", tenant_id=context_a.organization_id)
    task_b = store.create_task(prompt="private B", provider="local", model="test", tenant_id=context_b.organization_id)
    assert [t["task_id"] for t in store.list_tasks(tenant_id=context_a.organization_id)] == [task_a["task_id"]]
    assert store.get_task(task_b["task_id"], tenant_id=context_a.organization_id) is None
    assert store.get_task(task_a["task_id"], tenant_id=context_b.organization_id) is None

def test_nonmember_cannot_resolve_tenant(tmp_path):
    orgs, access, tenants = setup(tmp_path / "tenant.sqlite3")
    org = access.create("Private Company", "owner")
    with pytest.raises(PermissionError):
        tenants.resolve(org["organization_id"], "outsider", "viewer")

def test_legacy_unassigned_tasks_are_not_returned_to_tenant(tmp_path):
    path = tmp_path / "legacy.sqlite3"
    store = TaskStore(path)
    legacy = store.create_task(prompt="legacy local task", provider="local", model="test")
    orgs, access, tenants = setup(path)
    org = access.create("Company", "owner")
    scoped = store.list_tasks(tenant_id=org["organization_id"])
    assert scoped == []
    assert store.get_task(legacy["task_id"], tenant_id=org["organization_id"]) is None
    assert store.get_task(legacy["task_id"])["tenant_id"] is None
