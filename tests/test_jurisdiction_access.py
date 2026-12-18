import pytest

from worldcore.auth import AuthService
from worldcore.jurisdiction_access import JurisdictionAccessControl


PASSWORD = "secure-password-long-123"


def create_user(auth, email):
    return auth.register(email=email, display_name=email.split("@")[0], password=PASSWORD)


def test_global_roles_require_active_accounts_and_are_separate_from_org_roles(tmp_path):
    auth = AuthService(str(tmp_path / "access.sqlite3"))
    admin = create_user(auth, "admin@example.com")
    reviewer = create_user(auth, "reviewer@example.com")
    access = JurisdictionAccessControl(tmp_path / "access.sqlite3", auth.store)
    access.seed_from_environment(admins=admin["user_id"])

    granted = access.grant(
        actor_id=admin["user_id"], subject_user_id=reviewer["user_id"], role="reviewer"
    )
    assert granted["role"] == "reviewer"
    assert access.require(reviewer["user_id"], "reviewer") == "reviewer"
    with pytest.raises(PermissionError):
        access.require(reviewer["user_id"], "global_admin")
    assert len(access.list_roles()) == 2


def test_only_global_admin_can_change_roles(tmp_path):
    auth = AuthService(str(tmp_path / "access.sqlite3"))
    admin = create_user(auth, "admin@example.com")
    reviewer = create_user(auth, "reviewer@example.com")
    outsider = create_user(auth, "outsider@example.com")
    access = JurisdictionAccessControl(tmp_path / "access.sqlite3", auth.store)
    access.seed_from_environment(admins=admin["user_id"])
    access.grant(actor_id=admin["user_id"], subject_user_id=reviewer["user_id"], role="reviewer")

    with pytest.raises(PermissionError):
        access.grant(actor_id=reviewer["user_id"], subject_user_id=outsider["user_id"], role="auditor")
    with pytest.raises(PermissionError):
        access.revoke(actor_id=reviewer["user_id"], subject_user_id=outsider["user_id"])


def test_global_admin_cannot_remove_last_global_admin(tmp_path):
    auth = AuthService(str(tmp_path / "access.sqlite3"))
    admin = create_user(auth, "admin@example.com")
    access = JurisdictionAccessControl(tmp_path / "access.sqlite3", auth.store)
    access.seed_from_environment(admins=admin["user_id"])

    with pytest.raises(ValueError, match="At least one global administrator"):
        access.revoke(actor_id=admin["user_id"], subject_user_id=admin["user_id"])
    with pytest.raises(ValueError, match="At least one global administrator"):
        access.grant(actor_id=admin["user_id"], subject_user_id=admin["user_id"], role="reviewer")


def test_environment_bootstrap_is_idempotent_and_requires_active_accounts(tmp_path):
    auth = AuthService(str(tmp_path / "access.sqlite3"))
    admin = create_user(auth, "admin@example.com")
    access = JurisdictionAccessControl(tmp_path / "access.sqlite3", auth.store)
    assert access.seed_from_environment(admins=admin["user_id"]) == {"global_admin": 1, "reviewer": 0}
    assert access.seed_from_environment(admins=admin["user_id"]) == {"global_admin": 0, "reviewer": 0}
    with pytest.raises(ValueError, match="active accounts"):
        access.seed_from_environment(reviewers="unknown-user-id")



def test_role_audit_outbox_is_durable_and_dispatch_is_idempotent(tmp_path):
    auth = AuthService(str(tmp_path / "access-audit.sqlite3"))
    admin = create_user(auth, "admin@example.com")
    reviewer = create_user(auth, "reviewer@example.com")
    access = JurisdictionAccessControl(tmp_path / "access-audit.sqlite3", auth.store)
    access.seed_from_environment(admins=admin["user_id"])
    access.grant(actor_id=admin["user_id"], subject_user_id=reviewer["user_id"], role="reviewer")

    pending = access.pending_audit_events()
    assert len(pending) == 2
    delivered = []
    result = access.dispatch_audit_events(
        lambda event_type, payload: delivered.append((event_type, payload))
    )
    assert result == {"delivered": 2, "remaining": 0}
    assert {event[1]["action"] for event in delivered} == {
        "bootstrap_grant", "role_granted_or_changed"
    }
    assert access.pending_audit_events() == []
