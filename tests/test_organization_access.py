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


@pytest.mark.parametrize("minimum", ["", "root", None, [], {}, 1])
def test_require_rejects_malformed_minimum_role(tmp_path, minimum):
    owner, member, store, access = fixture(tmp_path)
    org = access.create("Acme", owner["user_id"])
    with pytest.raises(PermissionError, match="valid organization"):
        access.require(org["organization_id"], owner["user_id"], minimum)


def test_require_rejects_missing_or_malformed_identity(tmp_path):
    owner, member, store, access = fixture(tmp_path)
    org = access.create("Acme", owner["user_id"])
    for organization_id, user_id in [
        ("", owner["user_id"]),
        (org["organization_id"], ""),
        (None, owner["user_id"]),
        (org["organization_id"], None),
    ]:
        with pytest.raises(PermissionError):
            access.require(organization_id, user_id)


def test_require_fails_closed_for_invalid_membership_role(tmp_path, monkeypatch):
    owner, member, store, access = fixture(tmp_path)
    org = access.create("Acme", owner["user_id"])
    monkeypatch.setattr(access, "role", lambda _org, _user: "global_admin")
    with pytest.raises(PermissionError, match="missing or invalid"):
        access.require(org["organization_id"], owner["user_id"], "viewer")
