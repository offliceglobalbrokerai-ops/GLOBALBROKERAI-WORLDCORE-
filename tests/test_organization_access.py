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


@pytest.mark.parametrize("role", [None, [], {}, 1, "root"])
def test_invite_rejects_malformed_role_without_type_error(tmp_path, role):
    owner, member, store, access = fixture(tmp_path)
    org = access.create("Acme", owner["user_id"])
    with pytest.raises(ValueError, match="invitation role"):
        access.invite(org["organization_id"], owner["user_id"], member["email"], role)


@pytest.mark.parametrize("lifetime", [True, False, 1.5, "3600", None])
def test_invite_rejects_non_integer_lifetime(tmp_path, lifetime):
    owner, member, store, access = fixture(tmp_path)
    org = access.create("Acme", owner["user_id"])
    with pytest.raises(ValueError, match="invitation lifetime"):
        access.invite(org["organization_id"], owner["user_id"], member["email"], lifetime=lifetime)


@pytest.mark.parametrize(
    "token,user,email",
    [(None, "user-1", "user@example.com"), ("", "user-1", "user@example.com"),
     ("token", None, "user@example.com"), ("token", "user-1", None)],
)
def test_accept_rejects_malformed_identity_inputs(tmp_path, token, user, email):
    owner, member, store, access = fixture(tmp_path)
    with pytest.raises(ValueError):
        access.accept(token, user, email)


@pytest.mark.parametrize("role", [None, [], {}, 1, "root"])
def test_change_role_rejects_malformed_role_without_type_error(tmp_path, role):
    owner, member, store, access = fixture(tmp_path)
    org = access.create("Acme", owner["user_id"])
    with pytest.raises(ValueError, match="organization role"):
        access.change_role(org["organization_id"], owner["user_id"], owner["user_id"], role)


def test_remove_rejects_missing_target_identity(tmp_path):
    owner, member, store, access = fixture(tmp_path)
    org = access.create("Acme", owner["user_id"])
    with pytest.raises(ValueError, match="target user"):
        access.remove(org["organization_id"], owner["user_id"], None)


@pytest.mark.parametrize(
    "name,creator",
    [(None, "user-1"), ([], "user-1"), ("Acme", None), ("Acme", {})],
)
def test_organization_store_rejects_non_text_creation_identity(tmp_path, name, creator):
    store = OrganizationStore(tmp_path / "store.sqlite3")
    with pytest.raises(ValueError, match="must be text"):
        store.create_organization(name=name, created_by=creator)


@pytest.mark.parametrize("role", [None, [], {}, 1])
def test_organization_store_rejects_malformed_member_role(tmp_path, role):
    store = OrganizationStore(tmp_path / "store.sqlite3")
    org = store.create_organization(name="Acme", created_by="owner")
    with pytest.raises(ValueError, match="New members"):
        store.add_member(org["organization_id"], "user-1", role)


@pytest.mark.parametrize("role", [None, [], {}, 1])
def test_organization_store_rejects_malformed_role_update(tmp_path, role):
    store = OrganizationStore(tmp_path / "store.sqlite3")
    org = store.create_organization(name="Acme", created_by="owner")
    with pytest.raises(ValueError, match="Unknown organization role"):
        store.set_member_role(org["organization_id"], "owner", role)


@pytest.mark.parametrize("organization_id,user_id", [(None, "user-1"), ("org", None), ("", "user-1")])
def test_organization_store_rejects_malformed_member_removal_identity(
    tmp_path, organization_id, user_id
):
    store = OrganizationStore(tmp_path / "store.sqlite3")
    with pytest.raises(ValueError, match="non-empty text"):
        store.remove_member(organization_id, user_id)


def test_invitation_acceptance_is_single_winner_under_concurrency(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    owner, member, store, access = fixture(tmp_path)
    org = access.create("Acme", owner["user_id"])
    invite = access.invite(
        org["organization_id"], owner["user_id"], member["email"], "viewer"
    )
    barrier = Barrier(2)

    def accept_once():
        barrier.wait()
        try:
            return access.accept(
                invite["invitation_token"], member["user_id"], member["email"]
            )
        except ValueError as exc:
            return exc

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _index: accept_once(), range(2)))

    successes = [result for result in results if isinstance(result, dict)]
    failures = [result for result in results if isinstance(result, ValueError)]
    assert len(successes) == 1
    assert len(failures) == 1
    members = store.list_members(org["organization_id"])
    assert [item["user_id"] for item in members].count(member["user_id"]) == 1
    history = access.history(org["organization_id"])
    assert sum(item["event_type"] == "member.invitation_accepted" for item in history) == 1


def test_role_change_and_removal_recheck_actor_inside_mutation_transaction(tmp_path):
    owner, member, store, access = fixture(tmp_path)
    org = access.create("Acme", owner["user_id"])
    oid = org["organization_id"]
    store.add_member(oid, member["user_id"], "member")

    with pytest.raises(PermissionError):
        access.change_role(oid, member["user_id"], member["user_id"], "admin")
    with pytest.raises(PermissionError):
        access.remove(oid, member["user_id"], owner["user_id"])

    assert access.role(oid, member["user_id"]) == "member"
    assert access.role(oid, owner["user_id"]) == "owner"


@pytest.mark.parametrize("organization_id,actor", [(None, "owner"), ("org", None), ("", "owner")])
def test_role_mutations_reject_malformed_actor_scope(tmp_path, organization_id, actor):
    owner, member, store, access = fixture(tmp_path)
    with pytest.raises(PermissionError, match="valid organization and actor"):
        access.change_role(organization_id, actor, "target", "member")
    with pytest.raises(PermissionError, match="valid organization and actor"):
        access.remove(organization_id, actor, "target")


def test_role_mutation_and_audit_commit_together(tmp_path):
    owner, member, store, access = fixture(tmp_path)
    org = access.create("Acme", owner["user_id"])
    oid = org["organization_id"]
    store.add_member(oid, member["user_id"], "member")

    result = access.change_role(oid, owner["user_id"], member["user_id"], "admin")
    assert result["role"] == "admin"
    history = access.history(oid)
    assert any(
        item["event_type"] == "member.role_changed"
        and item["subject_user_id"] == member["user_id"]
        for item in history
    )
    assert access.remove(oid, owner["user_id"], member["user_id"]) is True
    assert access.role(oid, member["user_id"]) is None
    assert any(
        item["event_type"] == "member.removed"
        and item["subject_user_id"] == member["user_id"]
        for item in access.history(oid)
    )
