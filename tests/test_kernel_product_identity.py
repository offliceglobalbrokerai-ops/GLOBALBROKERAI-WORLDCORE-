import base64
import time

import pytest
from cryptography.fernet import Fernet

from worldcore.kernel_product.identity import IdentityError, IdentityStore, _totp


@pytest.fixture
def store(tmp_path):
    return IdentityStore(tmp_path / "identity.sqlite3", encryption_key=Fernet.generate_key().decode())


def test_registration_login_session_and_logout(store):
    user = store.register("Test.User@example.com", "a sufficiently long password")
    assert user["email"] == "test.user@example.com"
    login = store.login("test.user@example.com", "a sufficiently long password")
    assert store.authenticate(login["access_token"])["user_id"] == user["user_id"]
    store.logout(login["access_token"])
    with pytest.raises(IdentityError):
        store.authenticate(login["access_token"])


def test_duplicate_registration_and_invalid_password_login_fail(store):
    store.register("one@example.com", "a sufficiently long password")
    with pytest.raises(IdentityError):
        store.register("ONE@example.com", "another sufficiently long password")
    with pytest.raises(IdentityError):
        store.login("one@example.com", "wrong password long enough")


def test_failed_logins_apply_temporary_lock(store):
    store.register("lock@example.com", "a sufficiently long password")
    for _ in range(5):
        with pytest.raises(IdentityError):
            store.login("lock@example.com", "incorrect password")
    with pytest.raises(IdentityError, match="temporarily locked"):
        store.login("lock@example.com", "a sufficiently long password")


def test_recovery_code_is_one_time_and_revokes_sessions(store):
    user = store.register("recover@example.com", "original long password")
    session = store.login("recover@example.com", "original long password")
    code = store.create_recovery_codes(user["user_id"], count=2)[0]
    store.recover_password("recover@example.com", code, "replacement long password")
    with pytest.raises(IdentityError):
        store.authenticate(session["access_token"])
    with pytest.raises(IdentityError):
        store.recover_password("recover@example.com", code, "third replacement password")
    assert store.login("recover@example.com", "replacement long password")


def test_mfa_enrollment_and_totp_replay_protection(store, monkeypatch):
    user = store.register("mfa@example.com", "a sufficiently long password")
    enrollment = store.begin_mfa_enrollment(user["user_id"])
    secret = base64.b32decode(enrollment["secret"] + "=" * ((8-len(enrollment["secret"]) % 8) % 8))
    counter = int(time.time() // 30)
    store.confirm_mfa_enrollment(user["user_id"], _totp(secret, counter))
    with pytest.raises(IdentityError):
        store.login("mfa@example.com", "a sufficiently long password")
    with pytest.raises(IdentityError):
        store.login("mfa@example.com", "a sufficiently long password", mfa_code=_totp(secret, counter))
    # A fresh time-step is required because a successful TOTP counter cannot be replayed.
    next_counter = counter + 1
    monkeypatch.setattr("worldcore.kernel_product.identity.time.time", lambda: next_counter * 30 + 1)
    assert store.login("mfa@example.com", "a sufficiently long password", mfa_code=_totp(secret, next_counter))


def test_audit_chain_is_valid_and_records_security_events(store):
    store.register("audit@example.com", "a sufficiently long password")
    store.login("audit@example.com", "a sufficiently long password")
    audit = store.audit_events()
    assert audit["integrity"] == "valid"
    assert any(item["action"] == "account.created" for item in audit["entries"])
    assert any(item["action"] == "session.created" for item in audit["entries"])


def test_revoke_all_sessions(store):
    user = store.register("revoke@example.com", "a sufficiently long password")
    first = store.login("revoke@example.com", "a sufficiently long password")
    second = store.login("revoke@example.com", "a sufficiently long password")
    assert store.revoke_all_sessions(user["user_id"]) == 2
    for token in (first["access_token"], second["access_token"]):
        with pytest.raises(IdentityError):
            store.authenticate(token)


def test_role_changes_require_live_owner_session_and_are_audited(store, monkeypatch):
    monkeypatch.setenv("WORLDCORE_IDENTITY_BOOTSTRAP_TOKEN", "bootstrap-secret-" + "x" * 40)
    store.bootstrap_owner("owner@example.com", "owner password sufficiently long", "bootstrap-secret-" + "x" * 40)
    user = store.register("role@example.com", "a sufficiently long password")
    owner_session = store.login("owner@example.com", "owner password sufficiently long")["access_token"]
    with pytest.raises(IdentityError):
        store.set_role("forged-token", user["user_id"], "security_admin")
    store.set_role(owner_session, user["user_id"], "operator")
    assert store.login("role@example.com", "a sufficiently long password")["user"]["role"] == "operator"
    with pytest.raises(IdentityError):
        store.bootstrap_owner("second@example.com", "another sufficiently long password", "bootstrap-secret-" + "x" * 40)
    audit = store.audit_events()
    change = next(item for item in audit["entries"] if item["action"] == "authorization.role_changed")
    assert change["detail"]["previous_role"] == "viewer"
    assert change["detail"]["new_role"] == "operator"


def test_owner_bootstrap_requires_strong_configured_one_time_secret(store, monkeypatch):
    with pytest.raises(IdentityError):
        store.bootstrap_owner("owner@example.com", "a sufficiently long password", "weak")
    monkeypatch.setenv("WORLDCORE_IDENTITY_BOOTSTRAP_TOKEN", "strong-bootstrap-secret-" + "x" * 40)
    owner = store.bootstrap_owner("owner@example.com", "a sufficiently long password", "strong-bootstrap-secret-" + "x" * 40)
    assert owner["role"] == "owner"


def test_sessions_expire_and_audit_rows_are_append_only(store, monkeypatch):
    store.register("expiry@example.com", "a sufficiently long password")
    session = store.login("expiry@example.com", "a sufficiently long password")
    monkeypatch.setattr("worldcore.kernel_product.identity.time.time", lambda: 10**12)
    with pytest.raises(IdentityError):
        store.authenticate(session["access_token"])
    with store._connect() as db:
        with pytest.raises(Exception, match="append-only"):
            db.execute("UPDATE identity_audit SET action='tampered' WHERE sequence=1")
        with pytest.raises(Exception, match="append-only"):
            db.execute("DELETE FROM identity_audit WHERE sequence=1")


def test_session_inventory_and_revoke_others_preserve_current_session(store):
    user = store.register("sessions@example.com", "a sufficiently long password")
    first = store.login("sessions@example.com", "a sufficiently long password")
    second = store.login("sessions@example.com", "a sufficiently long password")
    assert len(store.list_sessions(user["user_id"])) == 2
    assert store.revoke_other_sessions(user["user_id"], first["access_token"]) == 1
    assert store.authenticate(first["access_token"])["user_id"] == user["user_id"]
    with pytest.raises(IdentityError):
        store.authenticate(second["access_token"])
    sessions = store.list_sessions(user["user_id"])
    assert sum(item["active"] for item in sessions) == 1


def test_tenant_creation_and_membership_require_owner_session(store, monkeypatch):
    secret = "tenant-bootstrap-secret-" + "x" * 40
    monkeypatch.setenv("WORLDCORE_IDENTITY_BOOTSTRAP_TOKEN", secret)
    store.bootstrap_owner("tenant-owner@example.com", "owner password sufficiently long", secret)
    member = store.register("tenant-member@example.com", "member password sufficiently long")
    owner_token = store.login("tenant-owner@example.com", "owner password sufficiently long")["access_token"]
    with pytest.raises(IdentityError):
        store.create_tenant("forged-token", "Workspace")
    workspace = store.create_tenant(owner_token, "North Division")
    store.assign_user_tenant(owner_token, member["user_id"], workspace["tenant_id"])
    assert store.list_tenants(member["user_id"]) == [workspace]
    assert len(store.list_tenants("missing-user", is_owner=True)) == 1
    assert store.authenticate(store.login("tenant-member@example.com", "member password sufficiently long")["access_token"])["tenant_id"] == workspace["tenant_id"]
    store.assign_user_tenant(owner_token, member["user_id"], None)
    assert store.list_tenants(member["user_id"]) == []


def test_module_access_grants_are_owner_controlled_and_hierarchical(store, monkeypatch):
    secret = "module-grant-secret-" + "x" * 40
    monkeypatch.setenv("WORLDCORE_IDENTITY_BOOTSTRAP_TOKEN", secret)
    store.bootstrap_owner("module-owner@example.com", "owner password sufficiently long", secret)
    member = store.register("module-member@example.com", "member password sufficiently long")
    owner_token = store.login("module-owner@example.com", "owner password sufficiently long")["access_token"]
    with pytest.raises(IdentityError, match="assigned workspace"):
        store.grant_module_access(owner_token, member["user_id"], "billing.core", "read")
    workspace = store.create_tenant(owner_token, "Module Workspace")
    store.assign_user_tenant(owner_token, member["user_id"], workspace["tenant_id"])
    member_token = store.login("module-member@example.com", "member password sufficiently long")["access_token"]
    with pytest.raises(IdentityError):
        store.grant_module_access(member_token, member["user_id"], "billing.core", "admin")
    assert not store.can_access_module(member["user_id"], "billing.core", "read")
    store.grant_module_access(owner_token, member["user_id"], "billing.core", "operate")
    assert store.can_access_module(member["user_id"], "billing.core", "read")
    assert store.can_access_module(member["user_id"], "billing.core", "operate")
    assert not store.can_access_module(member["user_id"], "billing.core", "admin")
    assert store.list_module_access(member["user_id"])[0]["permission"] == "operate"
    other_workspace = store.create_tenant(owner_token, "Other Workspace")
    store.assign_user_tenant(owner_token, member["user_id"], other_workspace["tenant_id"])
    assert not store.can_access_module(member["user_id"], "billing.core", "read")
    assert store.list_module_access(member["user_id"]) == []
    assert any(item["action"] == "authorization.module_access_granted" for item in store.audit_events()["entries"])


def test_owner_bootstrap_stays_consumed_after_last_owner_is_demoted(store, monkeypatch):
    secret = "permanent-bootstrap-secret-" + "x" * 40
    monkeypatch.setenv("WORLDCORE_IDENTITY_BOOTSTRAP_TOKEN", secret)
    owner = store.bootstrap_owner(
        "permanent-owner@example.com",
        "owner password sufficiently long",
        secret,
    )
    owner_token = store.login(
        "permanent-owner@example.com",
        "owner password sufficiently long",
    )["access_token"]

    # Demoting the only owner must not reopen the bootstrap endpoint.
    store.set_role(owner_token, owner["user_id"], "viewer")
    with pytest.raises(IdentityError, match="already closed"):
        store.bootstrap_owner(
            "replacement-owner@example.com",
            "replacement password sufficiently long",
            secret,
        )


def test_existing_owner_database_migration_marks_bootstrap_consumed(store, monkeypatch):
    secret = "legacy-owner-bootstrap-secret-" + "x" * 40
    monkeypatch.setenv("WORLDCORE_IDENTITY_BOOTSTRAP_TOKEN", secret)
    store.bootstrap_owner(
        "legacy-owner@example.com",
        "owner password sufficiently long",
        secret,
    )
    # Simulate an identity database created before the permanent marker existed.
    with store._connect() as db:
        db.execute("DROP TABLE identity_settings")

    store.initialize()
    with store._connect() as db:
        marker = db.execute(
            "SELECT setting_value FROM identity_settings "
            "WHERE setting_key='owner_bootstrap_consumed'"
        ).fetchone()
    assert marker is not None
    assert marker["setting_value"] == "1"
    with pytest.raises(IdentityError, match="already closed"):
        store.bootstrap_owner(
            "second-legacy-owner@example.com",
            "another password sufficiently long",
            secret,
        )


def test_worker_security_event_requires_live_authorized_session_and_preserves_audit_chain(
    store, monkeypatch
):
    secret = "worker-audit-bootstrap-" + "x" * 40
    monkeypatch.setenv("WORLDCORE_IDENTITY_BOOTSTRAP_TOKEN", secret)
    store.bootstrap_owner(
        "worker-audit-owner@example.com",
        "owner password sufficiently long",
        secret,
    )
    member = store.register("worker-audit@example.com", "a sufficiently long password")
    owner_token = store.login(
        "worker-audit-owner@example.com", "owner password sufficiently long"
    )["access_token"]
    workspace = store.create_tenant(owner_token, "Worker Audit Workspace")
    store.assign_user_tenant(owner_token, member["user_id"], workspace["tenant_id"])
    store.set_role(owner_token, member["user_id"], "operator")
    store.grant_module_access(
        owner_token, member["user_id"], "module.alpha", "operate"
    )
    session = store.login("worker-audit@example.com", "a sufficiently long password")
    detail = {
        "execution_id": "exec-audit-1",
        "tenant_id": workspace["tenant_id"],
        "module_id": "module.alpha",
    }
    store.record_security_event(
        session["access_token"], "kernel.worker.cancel_requested", detail
    )
    audit = store.audit_events()
    assert audit["integrity"] == "valid"
    event = next(
        item for item in audit["entries"]
        if item["action"] == "kernel.worker.cancel_requested"
    )
    assert event["actor_id"] == session["user"]["user_id"]
    assert event["detail"]["execution_id"] == "exec-audit-1"

    store.logout(session["access_token"])
    with pytest.raises(IdentityError, match="live session"):
        store.record_security_event(
            session["access_token"], "kernel.worker.cancel_requested", detail
        )


def test_worker_cancellation_audit_rejects_missing_module_operate_grant(store, monkeypatch):
    secret = "worker-audit-deny-" + "x" * 40
    monkeypatch.setenv("WORLDCORE_IDENTITY_BOOTSTRAP_TOKEN", secret)
    store.bootstrap_owner(
        "worker-deny-owner@example.com",
        "owner password sufficiently long",
        secret,
    )
    member = store.register("worker-deny@example.com", "a sufficiently long password")
    owner_token = store.login(
        "worker-deny-owner@example.com", "owner password sufficiently long"
    )["access_token"]
    workspace = store.create_tenant(owner_token, "Worker Deny Workspace")
    store.assign_user_tenant(owner_token, member["user_id"], workspace["tenant_id"])
    store.set_role(owner_token, member["user_id"], "operator")
    session = store.login("worker-deny@example.com", "a sufficiently long password")
    with pytest.raises(IdentityError, match="module operate"):
        store.record_security_event(
            session["access_token"],
            "kernel.worker.cancel_requested",
            {
                "execution_id": "exec-denied",
                "tenant_id": workspace["tenant_id"],
                "module_id": "module.alpha",
            },
        )



def test_worker_admission_audit_requires_current_workspace_owner(store, monkeypatch):
    secret = "worker-admission-owner-" + "x" * 40
    monkeypatch.setenv("WORLDCORE_IDENTITY_BOOTSTRAP_TOKEN", secret)
    store.bootstrap_owner(
        "admission-owner@example.com",
        "a sufficiently long owner password",
        secret,
    )
    owner_token = store.login(
        "admission-owner@example.com", "a sufficiently long owner password"
    )["access_token"]
    workspace = store.create_tenant(owner_token, "Admission Workspace")
    detail = {"tenant_id": workspace["tenant_id"], "accepting": False}

    store.record_security_event(
        owner_token, "kernel.worker.admission_changed", detail
    )
    event = next(
        item for item in store.audit_events()["entries"]
        if item["action"] == "kernel.worker.admission_changed"
    )
    assert event["detail"] == detail

    store.set_role(owner_token, store.authenticate(owner_token)["user_id"], "operator")
    with pytest.raises(IdentityError, match="workspace owner"):
        store.record_security_event(
            owner_token, "kernel.worker.admission_changed",
            {"tenant_id": workspace["tenant_id"], "accepting": True},
        )
