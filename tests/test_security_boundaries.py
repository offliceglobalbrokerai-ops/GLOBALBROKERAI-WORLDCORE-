"""Negative tests for tenant and plugin security boundaries.

These tests exercise the isolated policy services. They do not prove that every
HTTP route or worker is wired through those services; route-coverage tests are
a separate release gate.
"""
import pytest

from worldcore.organization_access import OrganizationAccessService
from worldcore.organizations import OrganizationStore
from worldcore.tenant_access import TenantAccessService
from worldcore.plugins.sandbox import (
    PluginProcessSupervisor,
    SandboxUnavailableError,
)
from worldcore.plugins.tenant_runtime_policy import TenantPluginRuntimePolicy


def make_org_services(tmp_path):
    store = OrganizationStore(tmp_path / "orgs.sqlite3")
    access = OrganizationAccessService(tmp_path / "access.sqlite3", store)
    return store, access


def test_tenant_context_requires_membership_and_minimum_role(tmp_path):
    store, access = make_org_services(tmp_path)
    org = store.create_organization(name="North", created_by="owner")
    org_id = org["organization_id"]
    store.add_member(org_id, "viewer", "viewer")
    tenants = TenantAccessService(access)

    assert tenants.resolve(org_id, "owner", "owner").role == "owner"
    assert tenants.resolve(org_id, "viewer", "viewer").role == "viewer"
    with pytest.raises(PermissionError):
        tenants.resolve(org_id, "viewer", "member")
    with pytest.raises(PermissionError):
        tenants.resolve(org_id, "outsider", "viewer")
    with pytest.raises(PermissionError):
        tenants.resolve("", "owner")
    with pytest.raises(PermissionError):
        tenants.resolve(org_id, "")


def test_tenant_resource_must_match_active_organization(tmp_path):
    store, access = make_org_services(tmp_path)
    org_a = store.create_organization(name="A", created_by="user")
    org_b = store.create_organization(name="B", created_by="user")
    tenants = TenantAccessService(access)
    context = tenants.resolve(org_a["organization_id"], "user", "owner")

    tenants.assert_resource_tenant(
        {"tenant_id": org_a["organization_id"]}, context
    )
    with pytest.raises(PermissionError):
        tenants.assert_resource_tenant(
            {"tenant_id": org_b["organization_id"]}, context
        )
    with pytest.raises(PermissionError):
        tenants.assert_resource_tenant({}, context)


def test_invitation_is_bound_to_email_expires_and_cannot_be_replayed(tmp_path):
    store, access = make_org_services(tmp_path)
    org = store.create_organization(name="A", created_by="owner")
    invitation = access.invite(
        org["organization_id"], "owner", "New.User@example.com",
        role="viewer", lifetime=600,
    )

    with pytest.raises(PermissionError):
        access.accept(invitation["invitation_token"], "user-1", "other@example.com")

    membership = access.accept(
        invitation["invitation_token"], "user-1", "new.user@example.com"
    )
    assert membership["role"] == "viewer"
    with pytest.raises(ValueError):
        access.accept(
            invitation["invitation_token"], "user-1", "new.user@example.com"
        )


def test_only_admin_or_owner_can_create_invitation_and_owner_is_protected(tmp_path):
    store, access = make_org_services(tmp_path)
    org = store.create_organization(name="A", created_by="owner")
    org_id = org["organization_id"]
    store.add_member(org_id, "member", "member")

    with pytest.raises(PermissionError):
        access.invite(org_id, "member", "x@example.com")
    with pytest.raises(PermissionError):
        access.remove(org_id, "member", "owner")
    with pytest.raises(PermissionError):
        access.change_role(org_id, "member", "member", "admin")


class FakeMetadata:
    def __init__(self, declaration):
        self.declaration = declaration
        self.calls = []

    def get(self, tenant_id, plugin_id):
        self.calls.append((tenant_id, plugin_id))
        return self.declaration


class FakePackages:
    def __init__(self, versions=None, health=None):
        self.versions = versions or [{"version": "1.0.0"}]
        self.health_result = health or {"healthy": True}
        self.calls = []

    def list_versions(self, tenant_id, plugin_id):
        self.calls.append(("versions", tenant_id, plugin_id))
        return self.versions

    def health(self, tenant_id, plugin_id, version):
        self.calls.append(("health", tenant_id, plugin_id, version))
        return self.health_result


def make_plugin_policy(*, declaration=None, versions=None, health=None, enabled=False):
    metadata = FakeMetadata(declaration)
    packages = FakePackages(versions, health)
    supervisor = PluginProcessSupervisor(["/reviewed/launcher"] if enabled else [])
    return TenantPluginRuntimePolicy(metadata, packages, supervisor), metadata, packages


def test_plugin_policy_denies_missing_tenant_declaration():
    policy, metadata, packages = make_plugin_policy()
    with pytest.raises(PermissionError, match="not declared"):
        policy.authorize(
            tenant_id="tenant-a", plugin_id="plugin-a",
            version="1.0.0", permission="read",
        )
    assert packages.calls == []


@pytest.mark.parametrize(
    "declaration, message",
    [
        ({"permissions": [], "granted_permissions": ["read"]}, "not declared"),
        ({"permissions": ["read"], "granted_permissions": []}, "not been granted"),
    ],
)
def test_plugin_policy_requires_declared_and_granted_permission(declaration, message):
    policy, metadata, packages = make_plugin_policy(declaration=declaration)
    with pytest.raises(PermissionError, match=message):
        policy.authorize(
            tenant_id="tenant-a", plugin_id="plugin-a",
            version="1.0.0", permission="read",
        )
    assert packages.calls == []


def test_plugin_policy_denies_uninstalled_version_and_unhealthy_package():
    declaration = {"permissions": ["read"], "granted_permissions": ["read"]}
    policy, _, packages = make_plugin_policy(
        declaration=declaration, versions=[{"version": "2.0.0"}]
    )
    with pytest.raises(PermissionError, match="not installed"):
        policy.authorize(
            tenant_id="tenant-a", plugin_id="plugin-a",
            version="1.0.0", permission="read",
        )

    policy, _, packages = make_plugin_policy(
        declaration=declaration, health={"healthy": False}
    )
    with pytest.raises(PermissionError, match="health check"):
        policy.authorize(
            tenant_id="tenant-a", plugin_id="plugin-a",
            version="1.0.0", permission="read",
        )


def test_plugin_execution_remains_disabled_without_reviewed_sandbox():
    declaration = {"permissions": ["read"], "granted_permissions": ["read"]}
    policy, _, _ = make_plugin_policy(declaration=declaration, enabled=False)
    with pytest.raises(SandboxUnavailableError):
        policy.authorize(
            tenant_id="tenant-a", plugin_id="plugin-a",
            version="1.0.0", permission="read",
        )


def test_plugin_policy_does_not_allow_blank_scope_values():
    declaration = {"permissions": ["read"], "granted_permissions": ["read"]}
    policy, _, _ = make_plugin_policy(declaration=declaration, enabled=True)
    with pytest.raises(ValueError):
        policy.authorize(
            tenant_id=" ", plugin_id="plugin-a",
            version="1.0.0", permission="read",
        )


def test_plugin_supervisor_fails_closed_when_launcher_is_missing(tmp_path):
    package = tmp_path / "plugin"
    package.mkdir()
    (package / "main.py").write_text("raise RuntimeError('must not execute')")

    supervisor = PluginProcessSupervisor()
    with pytest.raises(SandboxUnavailableError):
        supervisor.execute(
            plugin_id="plugin-a", version="1.0.0",
            package_root=package, entrypoint="main.py", payload={},
        )


def test_plugin_supervisor_rejects_path_traversal_before_launch(tmp_path):
    package = tmp_path / "plugin"
    package.mkdir()
    supervisor = PluginProcessSupervisor(["/reviewed/launcher"])

    with pytest.raises(ValueError, match="safe relative path"):
        supervisor.execute(
            plugin_id="plugin-a", version="1.0.0",
            package_root=package, entrypoint="../outside.py", payload={},
        )
