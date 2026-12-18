from __future__ import annotations

import pytest

from worldcore.business_os import BusinessOSStore


def test_catalogue_contains_twenty_resource_families(tmp_path):
    store = BusinessOSStore(tmp_path / "business.db")
    assert len(store.resource_types()) == 20
    assert "business_profiles" in store.resource_types()
    assert "workflows" in store.resource_types()


def test_create_and_list_are_tenant_scoped(tmp_path):
    store = BusinessOSStore(tmp_path / "business.db")
    record = store.create(
        tenant_id="org-a", resource_type="customers", name="Acme",
        actor_id="user-a", data={"industry": "manufacturing"},
    )
    assert record["tenant_id"] == "org-a"
    assert record["data"] == {"industry": "manufacturing"}
    assert len(store.list(tenant_id="org-a", resource_type="customers")) == 1
    assert store.list(tenant_id="org-b", resource_type="customers") == []
    assert store.get(
        tenant_id="org-b", resource_type="customers",
        resource_id=record["resource_id"],
    ) is None


def test_resource_status_is_type_specific(tmp_path):
    store = BusinessOSStore(tmp_path / "business.db")
    with pytest.raises(ValueError, match="Invalid status"):
        store.create(
            tenant_id="org-a", resource_type="invoices", name="Invoice",
            actor_id="user-a", status="won",
        )


def test_update_requires_current_version_and_records_audit(tmp_path):
    store = BusinessOSStore(tmp_path / "business.db")
    record = store.create(
        tenant_id="org-a", resource_type="projects", name="Launch",
        actor_id="user-a",
    )
    updated = store.update(
        tenant_id="org-a", resource_type="projects",
        resource_id=record["resource_id"], actor_id="user-a",
        expected_version=1, status="active",
    )
    assert updated is not None
    assert updated["version"] == 2
    assert updated["status"] == "active"
    assert store.update(
        tenant_id="org-a", resource_type="projects",
        resource_id=record["resource_id"], actor_id="user-b",
        expected_version=1, name="Stale write",
    ) is None
    events = store.audit_history(
        tenant_id="org-a", resource_id=record["resource_id"],
    )
    assert [event["action"] for event in events] == ["updated", "created"]


def test_archive_is_soft_and_version_checked(tmp_path):
    store = BusinessOSStore(tmp_path / "business.db")
    record = store.create(
        tenant_id="org-a", resource_type="vendors", name="Supplier",
        actor_id="user-a",
    )
    archived = store.archive(
        tenant_id="org-a", resource_type="vendors",
        resource_id=record["resource_id"], actor_id="user-a",
        expected_version=1,
    )
    assert archived is not None
    assert archived["status"] == "archived"
    assert store.get(
        tenant_id="org-a", resource_type="vendors",
        resource_id=record["resource_id"],
    ) is not None


def test_secret_and_payment_card_fields_are_rejected(tmp_path):
    store = BusinessOSStore(tmp_path / "business.db")
    with pytest.raises(ValueError, match="Credentials"):
        store.create(
            tenant_id="org-a", resource_type="customers", name="Customer",
            actor_id="user-a", data={"integration": {"api_key": "do-not-store"}},
        )
    with pytest.raises(ValueError, match="Credentials"):
        store.create(
            tenant_id="org-a", resource_type="orders", name="Order",
            actor_id="user-a", data={"card_number": "4111111111111111"},
        )


def test_json_payload_limits_are_enforced(tmp_path):
    store = BusinessOSStore(tmp_path / "business.db")
    with pytest.raises(ValueError, match="32 KB"):
        store.create(
            tenant_id="org-a", resource_type="documents", name="Large",
            actor_id="user-a", data={"content": "x" * 33_000},
        )


def test_search_and_pagination_are_bounded(tmp_path):
    store = BusinessOSStore(tmp_path / "business.db")
    for name in ("Northwind", "Contoso", "Northstar"):
        store.create(
            tenant_id="org-a", resource_type="customers", name=name,
            actor_id="user-a",
        )
    matches = store.list(
        tenant_id="org-a", resource_type="customers", query="North", limit=1,
    )
    assert len(matches) == 1
    with pytest.raises(ValueError, match="pagination"):
        store.list(
            tenant_id="org-a", resource_type="customers", limit=101,
        )


def test_in_memory_database_persists_across_repository_connections():
    store = BusinessOSStore(":memory:")
    record = store.create(
        tenant_id="org-a", resource_type="business_profiles",
        name="Acme Workspace", actor_id="user-a",
    )
    assert store.get(
        tenant_id="org-a", resource_type="business_profiles",
        resource_id=record["resource_id"],
    ) is not None
