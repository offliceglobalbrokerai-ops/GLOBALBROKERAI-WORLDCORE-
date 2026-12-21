"""Organization access service regression tests."""
import pytest
from worldcore.auth import AuthService
from worldcore.organization_access import OrganizationAccessService
from worldcore.organizations import OrganizationStore

def fixture(tmp_path):
    path=tmp_path/"org.sqlite3"; auth=AuthService(str(path))
    owner=auth.register(email="owner@example.com",display_name="Owner",password="long-owner-password-123")
    member=auth.register(email="member@example.com",display_name="Member",password="long-member-password-123")
    store=OrganizationStore(path); access=OrganizationAccessService(path,store)
    return owner,member,store,access

def test_invitation_email_binding_and_single_use(tmp_path):
    owner,member,store,access=fixture(tmp_path)
    org=access.create("Acme",owner["user_id"])
    invite=access.invite(org["organization_id"],owner["user_id"],member["email"],"viewer")
    with pytest.raises(PermissionError):
        access.accept(invite["invitation_token"],"wrong-user","other@example.com")
    result=access.accept(invite["invitation_token"],member["user_id"],member["email"])
    assert result["role"]=="viewer"
    with pytest.raises(ValueError):
        access.accept(invite["invitation_token"],member["user_id"],member["email"])
    assert access.history(org["organization_id"])

def test_member_cannot_invite_and_admin_cannot_remove_owner(tmp_path):
    owner,member,store,access=fixture(tmp_path)
    org=access.create("Acme",owner["user_id"]); oid=org["organization_id"]
    store.add_member(oid,member["user_id"],"member")
    with pytest.raises(PermissionError):
        access.invite(oid,member["user_id"],"new@example.com")
    store.set_member_role(oid,member["user_id"],"admin")
    with pytest.raises(PermissionError):
        access.remove(oid,member["user_id"],owner["user_id"])

def test_last_owner_protection_is_preserved(tmp_path):
    owner,member,store,access=fixture(tmp_path)
    org=access.create("Acme",owner["user_id"]); oid=org["organization_id"]
    with pytest.raises(ValueError):
        access.change_role(oid,owner["user_id"],owner["user_id"],"member")

def test_failed_invitation_acceptance_rolls_back_token_consumption(tmp_path):
    owner, member, store, access = fixture(tmp_path)
    org = access.create("Acme", owner["user_id"])
    org_id = org["organization_id"]
    store.add_member(org_id, member["user_id"], "member")
    invite = access.invite(org_id, owner["user_id"], member["email"], "viewer")

    with pytest.raises(ValueError, match="already a member"):
        access.accept(invite["invitation_token"], member["user_id"], member["email"])

    # The failed membership insert must not burn the invitation token.
    assert store.remove_member(org_id, member["user_id"])
    accepted = access.accept(invite["invitation_token"], member["user_id"], member["email"])
    assert accepted["role"] == "viewer"
    events = access.history(org_id)
    assert any(event["event_type"] == "member.invitation_accepted" for event in events)

def test_only_owner_can_manage_admin_and_transfer_ownership(tmp_path):
    owner, member, store, access = fixture(tmp_path)
    auth = AuthService(tmp_path / "org.sqlite3")
    other_admin = auth.register(
        email="admin@example.com", display_name="Admin",
        password="long-admin-password-123",
    )
    org = access.create("Acme", owner["user_id"])
    oid = org["organization_id"]
    store.add_member(oid, member["user_id"], "admin")
    store.add_member(oid, other_admin["user_id"], "admin")

    with pytest.raises(PermissionError, match="administrator roles"):
        access.change_role(oid, member["user_id"], other_admin["user_id"], "viewer")
    with pytest.raises(PermissionError, match="remove administrators"):
        access.remove(oid, member["user_id"], other_admin["user_id"])
    with pytest.raises(PermissionError):
        access.transfer_ownership(oid, member["user_id"], other_admin["user_id"])

    result = access.transfer_ownership(oid, owner["user_id"], member["user_id"])
    assert result["role"] == "owner"
    roles = {item["user_id"]: item["role"] for item in store.list_members(oid)}
    assert roles[owner["user_id"]] == "admin"
    assert roles[member["user_id"]] == "owner"
    assert roles[other_admin["user_id"]] == "admin"
    assert access.history(oid)[0]["event_type"] == "organization.ownership_transferred"


def test_ownership_transfer_requires_existing_different_member(tmp_path):
    owner, member, store, access = fixture(tmp_path)
    org = access.create("Acme", owner["user_id"])
    oid = org["organization_id"]
    with pytest.raises(ValueError):
        access.transfer_ownership(oid, owner["user_id"], owner["user_id"])
    with pytest.raises(KeyError):
        access.transfer_ownership(oid, owner["user_id"], member["user_id"])
    assert access.role(oid, owner["user_id"]) == "owner"
