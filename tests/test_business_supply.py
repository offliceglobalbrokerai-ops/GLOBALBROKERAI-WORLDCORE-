from __future__ import annotations

import sqlite3

import pytest

from worldcore.business_supply import BusinessSupplyStore


def _setup(store: BusinessSupplyStore):
    vendor = store.create_vendor(
        tenant_id="tenant-a", actor_id="member-1",
        vendor_code="V-01", name="Supplier One",
    )
    item = store.create_inventory_item(
        tenant_id="tenant-a", actor_id="member-1",
        sku="MAT-01", name="Raw material", unit="pcs", reorder_point=2,
    )
    return vendor, item


def _purchase_order(store: BusinessSupplyStore, vendor: dict, item: dict):
    return store.create_purchase_order(
        tenant_id="tenant-a", actor_id="member-1",
        order_number="PO-100", vendor_id=vendor["vendor_id"],
        currency_code="EUR",
        lines=[{"item_id": item["item_id"], "quantity": 10, "unit_cost_minor": 250}],
    )


def test_supply_tenant_isolation_and_unique_vendor_and_inventory_codes():
    store = BusinessSupplyStore(":memory:")
    vendor, item = _setup(store)
    assert store.list_vendors(tenant_id="tenant-b") == []
    assert store.list_inventory(tenant_id="tenant-b") == []
    with pytest.raises(ValueError):
        store.create_vendor(
            tenant_id="tenant-a", actor_id="member-1",
            vendor_code="V-01", name="Duplicate",
        )
    with pytest.raises(ValueError):
        store.create_inventory_item(
            tenant_id="tenant-a", actor_id="member-1",
            sku="MAT-01", name="Duplicate", unit="pcs",
        )
    assert vendor["tenant_id"] == item["tenant_id"] == "tenant-a"


def test_purchase_order_receipt_updates_stock_and_tracks_partial_receipts():
    store = BusinessSupplyStore(":memory:")
    vendor, item = _setup(store)
    po = _purchase_order(store, vendor, item)
    assert po["total_minor"] == 2500
    submitted = store.transition_purchase_order(
        tenant_id="tenant-a", actor_id="member-1",
        purchase_order_id=po["purchase_order_id"],
        expected_version=1, status="submitted",
    )
    assert submitted["status"] == "submitted"
    line_id = submitted["lines"][0]["line_id"]
    partial = store.receive_purchase_order(
        tenant_id="tenant-a", actor_id="member-1",
        purchase_order_id=po["purchase_order_id"],
        receipt_reference="test-receipt-1",
        receipts=[{"line_id": line_id, "quantity": 4}],
    )
    replay = store.receive_purchase_order(
        tenant_id="tenant-a", actor_id="member-1",
        purchase_order_id=po["purchase_order_id"],
        receipt_reference="test-receipt-1",
        receipts=[{"line_id": line_id, "quantity": 4}],
    )
    assert replay["receipt_replayed"] is True
    assert store.list_inventory(tenant_id="tenant-a")[0]["on_hand"] == 4
    with pytest.raises(ValueError):
        store.receive_purchase_order(
            tenant_id="tenant-a", actor_id="member-1",
            purchase_order_id=po["purchase_order_id"],
            receipt_reference="test-receipt-1",
            receipts=[{"line_id": line_id, "quantity": 3}],
        )
    assert partial["status"] == "partially_received"
    stock = store.list_inventory(tenant_id="tenant-a")[0]
    assert (stock["on_hand"], stock["reserved"], stock["available"]) == (4, 0, 4)
    completed = store.receive_purchase_order(
        tenant_id="tenant-a", actor_id="member-1",
        purchase_order_id=po["purchase_order_id"],
        receipt_reference="test-receipt-2",
        receipts=[{"line_id": line_id, "quantity": 6}],
    )
    assert completed["status"] == "received"
    assert store.list_inventory(tenant_id="tenant-a")[0]["on_hand"] == 10
    assert len(store.stock_movements(
        tenant_id="tenant-a", item_id=item["item_id"],
    )) == 2


def test_purchase_order_rejects_over_receipt_and_cross_tenant_vendor_or_item():
    store = BusinessSupplyStore(":memory:")
    vendor, item = _setup(store)
    with pytest.raises(ValueError):
        store.create_purchase_order(
            tenant_id="tenant-b", actor_id="member-b", order_number="PO-X",
            vendor_id=vendor["vendor_id"], currency_code="EUR",
            lines=[{"item_id": item["item_id"], "quantity": 1, "unit_cost_minor": 1}],
        )
    po = _purchase_order(store, vendor, item)
    submitted = store.transition_purchase_order(
        tenant_id="tenant-a", actor_id="member-1",
        purchase_order_id=po["purchase_order_id"], expected_version=1, status="submitted",
    )
    with pytest.raises(ValueError):
        store.receive_purchase_order(
            tenant_id="tenant-a", actor_id="member-1",
            purchase_order_id=po["purchase_order_id"],
            receipt_reference="test-receipt-3",
            receipts=[{"line_id": submitted["lines"][0]["line_id"], "quantity": 11}],
        )
    assert store.list_inventory(tenant_id="tenant-a")[0]["on_hand"] == 0


def test_stock_reservations_enforce_available_quantity_and_fulfill_atomically():
    store = BusinessSupplyStore(":memory:")
    vendor, item = _setup(store)
    po = _purchase_order(store, vendor, item)
    submitted = store.transition_purchase_order(
        tenant_id="tenant-a", actor_id="member-1",
        purchase_order_id=po["purchase_order_id"], expected_version=1, status="submitted",
    )
    store.receive_purchase_order(
        tenant_id="tenant-a", actor_id="member-1",
        purchase_order_id=po["purchase_order_id"],
        receipt_reference="test-receipt-4",
        receipts=[{"line_id": submitted["lines"][0]["line_id"], "quantity": 10}],
    )
    reservation = store.reserve_stock(
        tenant_id="tenant-a", actor_id="member-1",
        item_id=item["item_id"], reference="order-500", quantity=7,
    )
    assert reservation["status"] == "active"
    with pytest.raises(ValueError):
        store.reserve_stock(
            tenant_id="tenant-a", actor_id="member-1",
            item_id=item["item_id"], reference="order-501", quantity=4,
        )
    fulfilled = store.release_reservation(
        tenant_id="tenant-a", actor_id="member-1",
        reservation_id=reservation["reservation_id"], fulfill=True,
    )
    assert fulfilled["status"] == "fulfilled"
    stock = store.list_inventory(tenant_id="tenant-a")[0]
    assert (stock["on_hand"], stock["reserved"], stock["available"]) == (3, 0, 3)
    with pytest.raises(ValueError):
        store.release_reservation(
            tenant_id="tenant-a", actor_id="member-1",
            reservation_id=reservation["reservation_id"], fulfill=False,
        )


def test_stock_reservation_release_does_not_consume_physical_stock():
    store = BusinessSupplyStore(":memory:")
    vendor, item = _setup(store)
    po = _purchase_order(store, vendor, item)
    submitted = store.transition_purchase_order(
        tenant_id="tenant-a", actor_id="member-1",
        purchase_order_id=po["purchase_order_id"], expected_version=1, status="submitted",
    )
    store.receive_purchase_order(
        tenant_id="tenant-a", actor_id="member-1",
        purchase_order_id=po["purchase_order_id"],
        receipt_reference="test-receipt-5",
        receipts=[{"line_id": submitted["lines"][0]["line_id"], "quantity": 5}],
    )
    reservation = store.reserve_stock(
        tenant_id="tenant-a", actor_id="member-1",
        item_id=item["item_id"], reference="order-release", quantity=3,
    )
    released = store.release_reservation(
        tenant_id="tenant-a", actor_id="member-1",
        reservation_id=reservation["reservation_id"], fulfill=False,
    )
    assert released["status"] == "released"
    stock = store.list_inventory(tenant_id="tenant-a")[0]
    assert (stock["on_hand"], stock["reserved"], stock["available"]) == (5, 0, 5)


def test_stock_movements_and_audit_are_immutable():
    store = BusinessSupplyStore(":memory:")
    vendor, item = _setup(store)
    po = _purchase_order(store, vendor, item)
    events = store.audit_history(
        tenant_id="tenant-a", entity_type="purchase_order", entity_id=po["purchase_order_id"],
    )
    assert events
    with store._connect() as db:
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("UPDATE supply_audit_events SET action='tampered' WHERE event_id=?",
                       (events[0]["event_id"],))
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("DELETE FROM supply_audit_events WHERE event_id=?",
                       (events[0]["event_id"],))


def test_stock_adjustments_are_versioned_and_cannot_break_reservations():
    store = BusinessSupplyStore(":memory:")
    _, item = _setup(store)
    stocked = store.adjust_stock(
        tenant_id="tenant-a", actor_id="member-1", item_id=item["item_id"],
        expected_version=1, quantity_delta=10, reason="Opening count",
    )
    assert (stocked["on_hand"], stocked["version"]) == (10, 2)
    with pytest.raises(ValueError):
        store.adjust_stock(
            tenant_id="tenant-a", actor_id="member-1", item_id=item["item_id"],
            expected_version=1, quantity_delta=1, reason="Stale count",
        )
    reservation = store.reserve_stock(
        tenant_id="tenant-a", actor_id="member-1", item_id=item["item_id"],
        reference="reserved-1", quantity=8,
    )
    with pytest.raises(ValueError):
        store.adjust_stock(
            tenant_id="tenant-a", actor_id="member-1", item_id=item["item_id"],
            expected_version=3, quantity_delta=-3, reason="Incorrect count",
        )
    corrected = store.adjust_stock(
        tenant_id="tenant-a", actor_id="member-1", item_id=item["item_id"],
        expected_version=3, quantity_delta=-2, reason="Verified count correction",
    )
    assert (corrected["on_hand"], corrected["reserved"], corrected["available"]) == (8, 8, 0)
    assert store.stock_movements(
        tenant_id="tenant-a", item_id=item["item_id"],
    )
