from __future__ import annotations

import pytest

from worldcore.business_sales import BusinessSalesStore


def _product(store: BusinessSalesStore, tenant: str = "tenant-a") -> dict:
    return store.create_product(
        tenant_id=tenant, actor_id="member-1", sku="SKU-1", name="Service",
        description="A service", currency_code="EUR", unit_price_minor=1250,
    )


def test_quote_requires_tenant_owned_active_products_and_currency_match():
    store = BusinessSalesStore(":memory:")
    product = _product(store)
    with pytest.raises(ValueError):
        store.create_quote(
            tenant_id="tenant-b", actor_id="member-2", quote_number="Q-1",
            currency_code="EUR", lines=[{"product_id": product["product_id"], "quantity": 1}],
        )
    with pytest.raises(ValueError):
        store.create_quote(
            tenant_id="tenant-a", actor_id="member-1", quote_number="Q-2",
            currency_code="USD", lines=[{"product_id": product["product_id"], "quantity": 1}],
        )


def test_quote_totals_tax_evidence_acceptance_and_idempotent_order_creation():
    store = BusinessSalesStore(":memory:")
    product = _product(store)
    quote = store.create_quote(
        tenant_id="tenant-a", actor_id="member-1", quote_number="Q-100",
        currency_code="EUR", customer_ref="customer-1",
        lines=[{"product_id": product["product_id"], "quantity": 2, "tax_minor": 525}],
    )
    assert (quote["net_minor"], quote["tax_minor"], quote["total_minor"]) == (2500, 525, 3025)
    with pytest.raises(ValueError):
        store.transition_quote(
            tenant_id="tenant-a", actor_id="member-1", quote_id=quote["quote_id"],
            expected_version=1, status="sent",
        )
    sent = store.transition_quote(
        tenant_id="tenant-a", actor_id="member-1", quote_id=quote["quote_id"],
        expected_version=1, status="sent", tax_review_reference="review://tax/1",
    )
    accepted = store.transition_quote(
        tenant_id="tenant-a", actor_id="customer-1", quote_id=quote["quote_id"],
        expected_version=2, status="accepted",
    )
    assert sent["status"] == "sent"
    assert accepted["status"] == "accepted"
    first = store.create_order_from_quote(
        tenant_id="tenant-a", actor_id="member-1", quote_id=quote["quote_id"], order_number="O-100",
    )
    second = store.create_order_from_quote(
        tenant_id="tenant-a", actor_id="member-1", quote_id=quote["quote_id"], order_number="O-101",
    )
    assert first["order_id"] == second["order_id"]
    assert first["status"] == "placed"


def test_order_state_machine_and_optimistic_versioning():
    store = BusinessSalesStore(":memory:")
    product = _product(store)
    quote = store.create_quote(
        tenant_id="tenant-a", actor_id="member-1", quote_number="Q-200",
        currency_code="EUR", lines=[{"product_id": product["product_id"], "quantity": 1}],
    )
    store.transition_quote(
        tenant_id="tenant-a", actor_id="member-1", quote_id=quote["quote_id"],
        expected_version=1, status="sent", tax_review_reference="tax-review",
    )
    store.transition_quote(
        tenant_id="tenant-a", actor_id="member-1", quote_id=quote["quote_id"],
        expected_version=2, status="accepted",
    )
    order = store.create_order_from_quote(
        tenant_id="tenant-a", actor_id="member-1", quote_id=quote["quote_id"], order_number="O-200",
    )
    confirmed = store.transition_order(
        tenant_id="tenant-a", actor_id="member-1", order_id=order["order_id"],
        expected_version=1, status="confirmed",
    )
    assert confirmed["version"] == 2
    with pytest.raises(ValueError):
        store.transition_order(
            tenant_id="tenant-a", actor_id="member-1", order_id=order["order_id"],
            expected_version=1, status="fulfilled",
        )
    fulfilled = store.transition_order(
        tenant_id="tenant-a", actor_id="member-1", order_id=order["order_id"],
        expected_version=2, status="fulfilled",
    )
    assert fulfilled["status"] == "fulfilled"
    with pytest.raises(ValueError):
        store.transition_order(
            tenant_id="tenant-a", actor_id="member-1", order_id=order["order_id"],
            expected_version=3, status="cancelled",
        )


def test_product_status_and_audit_are_tenant_scoped():
    store = BusinessSalesStore(":memory:")
    product = _product(store)
    assert store.list_products(tenant_id="tenant-b") == []
    inactive = store.set_product_status(
        tenant_id="tenant-a", actor_id="member-1", product_id=product["product_id"],
        expected_version=1, status="inactive",
    )
    assert inactive["status"] == "inactive"
    assert store.list_products(tenant_id="tenant-a", status="active") == []
    assert store.audit_history(
        tenant_id="tenant-a", entity_type="product", entity_id=product["product_id"],
    )
    assert store.audit_history(
        tenant_id="tenant-b", entity_type="product", entity_id=product["product_id"],
    ) == []
