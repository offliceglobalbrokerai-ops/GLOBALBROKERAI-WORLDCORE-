"""Tenant authorization and isolation boundary tests."""
import pytest

from worldcore.organization_access import OrganizationAccessService
from worldcore.organizations import OrganizationStore
from worldcore.tenant_access import TenantAccessService


def tenant_fixture(path):
    store = OrganizationStore(path)
    access = OrganizationAccessService(path, store)
    return store, access, TenantAccessService(access)


def test_tenant_context_exposes_canonical_tenant_id(tmp_path):
    _, access, tenants = tenant_fixture(tmp_path / "tenant.sqlite3")
    org = access.create("Acme", "owner")
    context = tenants.resolve(org["organization_id"], "owner", "owner")
    assert context.tenant_id == context.organization_id


def test_tenant_permissions_follow_membership_role(tmp_path):
    store, access, tenants = tenant_fixture(tmp_path / "tenant.sqlite3")
    org = access.create("Acme", "owner")
    oid = org["organization_id"]
    store.add_member(oid, "writer", "member")
    store.add_member(oid, "reader", "viewer")

    writer = tenants.resolve(oid, "writer")
    reader = tenants.resolve(oid, "reader", "viewer")
    tenants.require_permission(writer, "tenant.write")
    tenants.require_permission(reader, "tenant.read")
    with pytest.raises(PermissionError):
        tenants.require_permission(reader, "tenant.write")
    with pytest.raises(PermissionError):
        tenants.require_permission(writer, "tenant.members.manage")


def test_resource_access_checks_both_tenant_and_role(tmp_path):
    store, access, tenants = tenant_fixture(tmp_path / "tenant.sqlite3")
    org = access.create("Acme", "owner")
    store.add_member(org["organization_id"], "reader", "viewer")
    context = tenants.resolve(org["organization_id"], "reader", "viewer")
    resource = {"resource_id": "doc-1", "tenant_id": org["organization_id"]}

    tenants.authorize_resource(resource, context, "tenant.read")
    with pytest.raises(PermissionError):
        tenants.authorize_resource(resource, context, "tenant.write")
    with pytest.raises(PermissionError):
        tenants.authorize_resource(
            {"resource_id": "foreign", "tenant_id": "another-tenant"},
            context,
            "tenant.read",
        )


def test_missing_or_untrusted_tenant_metadata_is_denied(tmp_path):
    _, access, tenants = tenant_fixture(tmp_path / "tenant.sqlite3")
    org = access.create("Acme", "owner")
    context = tenants.resolve(org["organization_id"], "owner", "owner")
    for resource in ({}, {"tenant_id": None}, {"tenant_id": ""}, None):
        with pytest.raises(PermissionError):
            tenants.assert_resource_tenant(resource, context)


def test_resolve_many_fails_closed_for_nonmember_and_duplicates(tmp_path):
    _, access, tenants = tenant_fixture(tmp_path / "tenant.sqlite3")
    org = access.create("Acme", "owner")
    assert len(tenants.resolve_many("owner", [org["organization_id"]])) == 1
    with pytest.raises(PermissionError):
        tenants.resolve_many("outsider", [org["organization_id"]])
    with pytest.raises(ValueError):
        tenants.resolve_many("owner", [org["organization_id"], org["organization_id"]])
