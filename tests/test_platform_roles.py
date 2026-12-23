"""Platform role engine security and persistence tests."""
import pytest

from worldcore.auth.roles import PlatformRoleService, PlatformRoleStore


def make_service(tmp_path):
    return PlatformRoleService(PlatformRoleStore(tmp_path / "platform-roles.sqlite3"))


def test_platform_role_bootstrap_is_one_time_and_explicit(tmp_path):
    roles = make_service(tmp_path)
    assert roles.bootstrap_first_admin("root-user") is True
    assert roles.bootstrap_first_admin("second-user") is False
    with pytest.raises(PermissionError):
        roles.bootstrap_first_admin("attacker")
    assert roles.roles_for("root-user") == ("platform_admin",)


def test_organization_role_does_not_grant_platform_authority(tmp_path):
    roles = make_service(tmp_path)
    with pytest.raises(PermissionError):
        roles.assign_role("organization-owner", "target-user", "platform_admin")
    assert roles.permissions_for("organization-owner") == frozenset()


def test_platform_admin_assigns_least_privilege_roles_and_audits(tmp_path):
    roles = make_service(tmp_path)
    roles.bootstrap_first_admin("root")
    assert roles.assign_role("root", "auditor", "security_auditor")
    assert roles.is_allowed("auditor", "platform.audit.read")
    assert roles.is_allowed("auditor", "platform.roles.read")
    assert not roles.is_allowed("auditor", "platform.roles.assign")
    assert not roles.is_allowed("auditor", "platform.settings.manage")
    with pytest.raises(PermissionError):
        roles.assign_role("auditor", "attacker", "platform_admin")
    events = roles.audit_for("root", "auditor")
    assert len(events) == 1
    assert events[0]["action"] == "assigned"


def test_role_grants_are_idempotent_and_revocation_is_immediate(tmp_path):
    roles = make_service(tmp_path)
    roles.bootstrap_first_admin("root")
    assert roles.assign_role("root", "operator", "support_operator") is True
    assert roles.assign_role("root", "operator", "support_operator") is False
    assert roles.is_allowed("operator", "platform.accounts.read")
    assert roles.revoke_role("root", "operator", "support_operator") is True
    assert not roles.is_allowed("operator", "platform.accounts.read")
    assert roles.revoke_role("root", "operator", "support_operator") is False


def test_last_platform_admin_cannot_be_revoked(tmp_path):
    roles = make_service(tmp_path)
    roles.bootstrap_first_admin("root")
    with pytest.raises(ValueError, match="last platform administrator"):
        roles.revoke_role("root", "root", "platform_admin")


def test_unknown_roles_and_permissions_fail_closed(tmp_path):
    roles = make_service(tmp_path)
    roles.bootstrap_first_admin("root")
    with pytest.raises(ValueError):
        roles.assign_role("root", "user", "superuser")
    assert not roles.is_allowed("root", "platform.*")
    assert not roles.is_allowed("root", "../platform.roles.assign")
    assert not roles.is_allowed("root", "")


def test_role_assignments_survive_service_restart(tmp_path):
    database = tmp_path / "persistent-platform-roles.sqlite3"
    first = PlatformRoleService(PlatformRoleStore(database))
    first.bootstrap_first_admin("root")
    first.assign_role("root", "auditor", "security_auditor")

    restarted = PlatformRoleService(PlatformRoleStore(database))
    assert restarted.roles_for("auditor") == ("security_auditor",)
    assert restarted.is_allowed("auditor", "platform.audit.read")


def test_second_admin_can_be_added_before_first_is_revoked(tmp_path):
    roles = make_service(tmp_path)
    roles.bootstrap_first_admin("root")
    assert roles.assign_role("root", "backup-admin", "platform_admin")
    assert roles.revoke_role("root", "root", "platform_admin")
    assert roles.roles_for("backup-admin") == ("platform_admin",)
