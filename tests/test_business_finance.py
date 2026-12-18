from __future__ import annotations

import sqlite3
import pytest

from worldcore.business_finance import BusinessFinanceStore


def make_invoice(store: BusinessFinanceStore, tenant: str = "org-a"):
    return store.create_invoice(
        tenant_id=tenant,
        actor_id="user-a",
        invoice_number="INV-2026-001",
        currency_code="EUR",
        due_date="2027-01-31",
        customer_ref="customer-1",
        lines=[
            {"description": "Consulting", "net_minor": 10000, "tax_minor": 2100},
            {"description": "Support", "net_minor": 5000, "tax_minor": 1050},
        ],
    )


def test_invoice_uses_integer_minor_units_and_tenant_scope(tmp_path):
    store = BusinessFinanceStore(tmp_path / "finance.db")
    invoice = make_invoice(store)
    assert invoice["net_minor"] == 15000
    assert invoice["tax_minor"] == 3150
    assert invoice["total_minor"] == 18150
    assert invoice["currency_code"] == "EUR"
    assert store.get_invoice(tenant_id="org-b", invoice_id=invoice["invoice_id"]) is None


def test_issue_requires_tax_review_reference_and_posts_balanced_journal(tmp_path):
    store = BusinessFinanceStore(tmp_path / "finance.db")
    invoice = make_invoice(store)
    with pytest.raises(ValueError, match="Tax review reference"):
        store.issue_invoice(
            tenant_id="org-a", invoice_id=invoice["invoice_id"],
            actor_id="user-a", tax_review_reference="",
        )
    issued = store.issue_invoice(
        tenant_id="org-a", invoice_id=invoice["invoice_id"],
        actor_id="user-a", tax_review_reference="review:jurisdiction:2026-12",
    )
    assert issued["status"] == "issued"
    entry = store.journal_entry(tenant_id="org-a", journal_entry_id=issued["journal_entry_id"])
    assert entry["debit_total_minor"] == entry["credit_total_minor"] == 18150


def test_invoice_number_is_unique_per_tenant(tmp_path):
    store = BusinessFinanceStore(tmp_path / "finance.db")
    make_invoice(store)
    with pytest.raises(ValueError, match="already exists"):
        make_invoice(store)


def test_invoice_rejects_float_amounts_and_invalid_currency(tmp_path):
    store = BusinessFinanceStore(tmp_path / "finance.db")
    with pytest.raises(ValueError, match="minor"):
        store.create_invoice(
            tenant_id="org-a", actor_id="user-a", invoice_number="INV-1",
            currency_code="EUR", due_date="2027-01-31",
            lines=[{"description": "Work", "net_minor": 10.5, "tax_minor": 0}],
        )
    with pytest.raises(ValueError, match="ISO currency"):
        store.create_invoice(
            tenant_id="org-a", actor_id="user-a", invoice_number="INV-2",
            currency_code="EURO", due_date="2027-01-31",
            lines=[{"description": "Work", "net_minor": 100, "tax_minor": 0}],
        )


def test_journal_entries_and_audit_are_immutable(tmp_path):
    store = BusinessFinanceStore(tmp_path / "finance.db")
    invoice = make_invoice(store)
    issued = store.issue_invoice(
        tenant_id="org-a", invoice_id=invoice["invoice_id"],
        actor_id="user-a", tax_review_reference="review:ref",
    )
    with sqlite3.connect(tmp_path / "finance.db") as db:
        with pytest.raises(sqlite3.IntegrityError, match="immutable"):
            db.execute(
                "UPDATE finance_journal_entries SET memo='tampered' WHERE journal_entry_id=?",
                (issued["journal_entry_id"],),
            )
        with pytest.raises(sqlite3.IntegrityError, match="immutable"):
            db.execute(
                "DELETE FROM finance_journal_lines WHERE journal_entry_id=?",
                (issued["journal_entry_id"],),
            )
