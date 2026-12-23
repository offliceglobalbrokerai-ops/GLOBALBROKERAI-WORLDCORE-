import pytest

from worldcore.kernel_product.authorization import (
    AuthorizationPolicy,
    Principal,
)


@pytest.fixture
def policy():
    return AuthorizationPolicy()


def test_viewer_can_read_global_status_but_worker_reads_need_tenant_scope(policy):
    viewer = Principal(actor_id="local-viewer", role="viewer")
    assert policy.allows(viewer, "kernel.status.read")
    assert not policy.allows(viewer, "kernel.workers.read")
    assert not policy.allows(viewer, "kernel.workers.control")


def test_operator_can_control_workers_only_inside_explicit_tenant_scope(policy):
    operator = Principal(
        actor_id="local-operator", role="operator", tenant_id="tenant-a"
    )
    assert policy.allows(
        operator, "kernel.workers.control", resource_tenant_id="tenant-a"
    )
    assert not policy.allows(
        operator, "kernel.workers.control", resource_tenant_id="tenant-b"
    )
    assert not policy.allows(operator, "kernel.workers.control")
    assert not policy.allows(operator, "kernel.policy.manage")


def test_security_admin_can_manage_security_but_not_users_or_roles(policy):
    admin = Principal(actor_id="security-team", role="security_admin")
    assert policy.allows(admin, "kernel.policy.manage")
    assert policy.allows(admin, "kernel.sandbox.manage")
    assert not policy.allows(admin, "kernel.users.manage")
    assert not policy.allows(admin, "kernel.roles.manage")


def test_owner_has_explicit_full_product_permissions(policy):
    owner = Principal(actor_id="product-owner", role="owner", tenant_id="tenant-a")
    assert policy.allows(owner, "kernel.users.manage")
    assert policy.allows(owner, "kernel.roles.manage")
    assert policy.allows(owner, "kernel.credentials.manage")
    assert policy.allows(
        owner, "kernel.audit.read", resource_tenant_id="tenant-a"
    )


def test_unknown_permission_and_unknown_role_fail_closed(policy):
    viewer = Principal(actor_id="viewer", role="viewer")
    assert not policy.allows(viewer, "kernel.arbitrary.execute")
    assert not policy.allows(viewer, [])
    with pytest.raises(ValueError, match="unknown role"):
        Principal(actor_id="actor", role="superuser")
    with pytest.raises(ValueError, match="unknown role"):
        Principal(actor_id="actor", role=None)


def test_tenant_scoped_permission_requires_matching_tenant(policy):
    actor = Principal(actor_id="tenant-user", role="viewer", tenant_id="tenant-a")
    assert policy.allows(
        actor, "kernel.workers.read", resource_tenant_id="tenant-a"
    )
    assert policy.allows(
        actor, "kernel.audit.read", resource_tenant_id="tenant-a"
    )
    assert not policy.allows(
        actor, "kernel.workers.read", resource_tenant_id="tenant-b"
    )
    assert not policy.allows(
        actor, "kernel.audit.read", resource_tenant_id="tenant-b"
    )
    global_actor = Principal(actor_id="global-viewer", role="viewer")
    assert not policy.allows(
        global_actor, "kernel.workers.read", resource_tenant_id="tenant-a"
    )


def test_require_raises_for_denied_permission(policy):
    viewer = Principal(actor_id="viewer", role="viewer")
    with pytest.raises(PermissionError, match="kernel.workers.control"):
        policy.require(viewer, "kernel.workers.control")


@pytest.mark.parametrize("actor_id", ["", " actor", "actor "])
def test_principal_rejects_invalid_actor_ids(actor_id):
    with pytest.raises(ValueError):
        Principal(actor_id=actor_id, role="viewer")


def test_all_roles_can_read_module_catalog_but_unknown_permissions_deny(policy):
    for role in ("viewer", "operator", "security_admin", "owner"):
        principal = Principal(actor_id="module-reader", role=role)
        assert policy.allows(principal, "kernel.modules.read")
    assert not policy.allows(Principal(actor_id="viewer", role="viewer"), "kernel.modules.manage")
