"""Organization registry persistence and ownership invariants."""
import pytest

from worldcore.organizations import OrganizationStore


def test_create_organization_assigns_creator_as_owner_and_persists(tmp_path):
    path = tmp_path / "organizations.sqlite3"
    store = OrganizationStore(path)
    org = store.create_organization(name="Acme", created_by="user-1")

    assert org["name"] == "Acme"
    assert store.list_members(org["organization_id"])[0]["role"] == "owner"
    assert OrganizationStore(path).get_organization(org["organization_id"]) == org


def test_membership_roles_and_user_organization_lookup(tmp_path):
    store = OrganizationStore(tmp_path / "org.sqlite3")
    org = store.create_organization(name="Acme", created_by="owner")
    store.add_member(org["organization_id"], "analyst", "viewer")

    assert store.list_organizations("analyst")[0]["organization_id"] == org["organization_id"]
    changed = store.set_member_role(org["organization_id"], "analyst", "admin")
    assert changed["role"] == "admin"
    assert store.remove_member(org["organization_id"], "analyst") is True
    assert store.remove_member(org["organization_id"], "analyst") is False


def test_last_owner_cannot_be_demoted_or_removed(tmp_path):
    store = OrganizationStore(tmp_path / "org.sqlite3")
    org = store.create_organization(name="Acme", created_by="owner")
    org_id = org["organization_id"]

    with pytest.raises(ValueError, match="at least one owner"):
        store.set_member_role(org_id, "owner", "member")
    with pytest.raises(ValueError, match="last owner"):
        store.remove_member(org_id, "owner")


def test_owner_can_transfer_ownership_before_leaving(tmp_path):
    store = OrganizationStore(tmp_path / "org.sqlite3")
    org = store.create_organization(name="Acme", created_by="owner")
    org_id = org["organization_id"]
    store.add_member(org_id, "successor")
    store.set_member_role(org_id, "successor", "owner")

    assert store.remove_member(org_id, "owner") is True
    assert store.list_members(org_id)[0]["role"] == "owner"


def test_rejects_invalid_roles_and_duplicate_members(tmp_path):
    store = OrganizationStore(tmp_path / "org.sqlite3")
    org = store.create_organization(name="Acme", created_by="owner")

    with pytest.raises(ValueError):
        store.add_member(org["organization_id"], "new-user", "superuser")
    with pytest.raises(ValueError, match="already a member"):
        store.add_member(org["organization_id"], "owner")
    with pytest.raises(ValueError, match="Unknown organization role"):
        store.set_member_role(org["organization_id"], "owner", "root")
