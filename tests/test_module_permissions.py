"""Durable module permission engine tests."""
import time

import pytest

from worldcore.kernel.permissions import ModulePermissionService, ModulePermissionStore


def service(path):
    store = ModulePermissionStore(path)
    return store, ModulePermissionService(store)


def test_permissions_are_deny_by_default_and_bound_to_principal_and_tenant(tmp_path):
    _, policy = service(tmp_path / "permissions.sqlite3")
    scope = dict(module_id="module.crm", principal_id="user.alice", capability="crm.read",
                 tenant_id="tenant.acme")
    assert policy.is_allowed(**scope) is False
    policy.grant(**scope, actor_id="admin.root")
    assert policy.is_allowed(**scope) is True
    assert policy.is_allowed(**{**scope, "principal_id": "user.bob"}) is False
    assert policy.is_allowed(**{**scope, "tenant_id": "tenant.other"}) is False
    assert policy.is_allowed(**{**scope, "tenant_id": None}) is False


def test_explicit_deny_overrides_allow_and_revocation_is_immediate(tmp_path):
    _, policy = service(tmp_path / "permissions.sqlite3")
    scope = dict(module_id="module.crm", principal_id="user.alice",
                 capability="crm.write", tenant_id="tenant.acme")
    allow_id = policy.grant(**scope, actor_id="admin.root", effect="allow")
    assert policy.is_allowed(**scope)
    deny_id = policy.grant(**scope, actor_id="admin.root", effect="deny")
    assert policy.is_allowed(**scope) is False
    assert policy.revoke(deny_id, "admin.root")
    assert policy.is_allowed(**scope) is True
    assert policy.revoke(allow_id, "admin.root")
    assert policy.is_allowed(**scope) is False


def test_expired_grant_does_not_authorize(tmp_path):
    _, policy = service(tmp_path / "permissions.sqlite3")
    scope = dict(module_id="module.files", principal_id="user.alice",
                 capability="files.read", tenant_id="tenant.acme")
    grant_id = policy.grant(**scope, actor_id="admin.root", expires_at=int(time.time()) + 1)
    assert policy.is_allowed(**scope)
    time.sleep(1.1)
    assert policy.is_allowed(**scope) is False
    assert policy.revoke(grant_id, "admin.root") is True


def test_grants_persist_and_audit_grant_and_revoke(tmp_path):
    path = tmp_path / "permissions.sqlite3"
    store, policy = service(path)
    grant_id = policy.grant(module_id="module.ai", principal_id="agent.writer",
                            capability="ai.generate", actor_id="admin.root")
    restarted = ModulePermissionService(ModulePermissionStore(path))
    assert restarted.is_allowed(module_id="module.ai", principal_id="agent.writer",
                                capability="ai.generate")
    assert restarted.revoke(grant_id, "admin.root")
    events = restarted.audit("module.ai")
    assert [event["event_type"] for event in events] == ["grant.revoked", "grant.created"]


def test_invalid_scope_and_unknown_effect_are_rejected_or_denied(tmp_path):
    _, policy = service(tmp_path / "permissions.sqlite3")
    with pytest.raises(ValueError):
        policy.grant(module_id="MODULE", principal_id="user.a", capability="files.read",
                     actor_id="admin.root")
    with pytest.raises(ValueError):
        policy.grant(module_id="module.a", principal_id="user.a", capability="files.read",
                     actor_id="admin.root", effect="maybe")
    assert policy.is_allowed(module_id="module.a", principal_id="user.a",
                             capability="files.read", tenant_id="../other") is False
    with pytest.raises(PermissionError):
        policy.require(module_id="module.a", principal_id="user.a", capability="files.read")


def test_audit_limit_is_bounded(tmp_path):
    _, policy = service(tmp_path / "permissions.sqlite3")
    with pytest.raises(ValueError):
        policy.audit("module.ai", 0)



def test_uuid_principal_tenant_and_actor_ids_are_supported(tmp_path):
    _, policy = service(tmp_path / "uuid-permissions.sqlite3")
    scope = dict(
        module_id="module.files",
        principal_id="123e4567-e89b-12d3-a456-426614174000",
        capability="files.read",
        tenant_id="123e4567-e89b-12d3-a456-426614174001",
    )
    grant_id = policy.grant(**scope, actor_id="123e4567-e89b-12d3-a456-426614174002")
    assert policy.is_allowed(**scope)
    assert policy.revoke(grant_id, "123e4567-e89b-12d3-a456-426614174002")
    assert not policy.is_allowed(**scope)
