"""Tenant-scoped product, quote and order lifecycle for WORLD BUSINESS OS.

This is an operational sales record system, not checkout or payment processing.
Tax amounts are explicit reviewed inputs; no statutory tax is calculated here.
"""
from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path
from threading import RLock
from typing import Any
from uuid import uuid4

_CURRENCY = re.compile(r"^[A-Z]{3}$")
_MAX = 9_000_000_000_000_000
_PRODUCT_STATES = {"active", "inactive"}
_QUOTE_STATES = {"draft", "sent", "accepted", "rejected", "expired"}
_ORDER_STATES = {"placed", "confirmed", "fulfilled", "cancelled"}
_TRANSITIONS = {
    "placed": {"confirmed", "cancelled"},
    "confirmed": {"fulfilled", "cancelled"},
    "fulfilled": set(),
    "cancelled": set(),
}


def _text(value: str, field: str, maximum: int) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{field} must be text")
    value = value.strip()
    if not value or len(value) > maximum:
        raise ValueError(f"{field} must contain 1 to {maximum} characters")
    return value


def _money(value: Any, field: str, *, allow_zero: bool = False) -> int:
    minimum = 0 if allow_zero else 1
    if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= _MAX:
        raise ValueError(f"{field} must be an integer in minor currency units")
    return value


class BusinessSalesStore:
    """SQLite product, quote and order store. Tenant scope must come from trusted API auth."""

    def __init__(self, database_path: str | Path = "data/worldcore.db") -> None:
        raw = str(database_path)
        self._lock = RLock()
        self._memory = raw == ":memory:"
        self.database_path = (
            "file:worldcore_sales_" + uuid4().hex + "?mode=memory&cache=shared"
            if self._memory else raw
        )
        self._keeper = sqlite3.connect(self.database_path, timeout=10, uri=True) if self._memory else None
        if not self._memory:
            Path(self.database_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.database_path, timeout=10, uri=self._memory)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        return db

    def _initialize(self) -> None:
        with self._lock, self._connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS business_products (
                    product_id TEXT PRIMARY KEY, tenant_id TEXT NOT NULL,
                    sku TEXT NOT NULL, name TEXT NOT NULL, description TEXT NOT NULL DEFAULT '',
                    currency_code TEXT NOT NULL CHECK(length(currency_code)=3),
                    unit_price_minor INTEGER NOT NULL CHECK(unit_price_minor > 0),
                    status TEXT NOT NULL CHECK(status IN ('active','inactive')),
                    created_by TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL DEFAULT(strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    updated_at TEXT NOT NULL DEFAULT(strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    UNIQUE(tenant_id,sku)
                );
                CREATE INDEX IF NOT EXISTS idx_business_products_tenant
                    ON business_products(tenant_id,status,name);
                CREATE TABLE IF NOT EXISTS business_quotes (
                    quote_id TEXT PRIMARY KEY, tenant_id TEXT NOT NULL,
                    quote_number TEXT NOT NULL, customer_ref TEXT,
                    currency_code TEXT NOT NULL CHECK(length(currency_code)=3),
                    lines_json TEXT NOT NULL, net_minor INTEGER NOT NULL,
                    tax_minor INTEGER NOT NULL, total_minor INTEGER NOT NULL,
                    status TEXT NOT NULL CHECK(status IN ('draft','sent','accepted','rejected','expired')),
                    tax_review_reference TEXT, created_by TEXT NOT NULL, updated_by TEXT NOT NULL,
                    version INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL DEFAULT(strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    updated_at TEXT NOT NULL DEFAULT(strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    UNIQUE(tenant_id,quote_number)
                );
                CREATE INDEX IF NOT EXISTS idx_business_quotes_tenant
                    ON business_quotes(tenant_id,status,created_at DESC);
                CREATE TABLE IF NOT EXISTS business_orders (
                    order_id TEXT PRIMARY KEY, tenant_id TEXT NOT NULL,
                    order_number TEXT NOT NULL, quote_id TEXT NOT NULL,
                    customer_ref TEXT, currency_code TEXT NOT NULL,
                    lines_json TEXT NOT NULL, net_minor INTEGER NOT NULL,
                    tax_minor INTEGER NOT NULL, total_minor INTEGER NOT NULL,
                    status TEXT NOT NULL CHECK(status IN ('placed','confirmed','fulfilled','cancelled')),
                    created_by TEXT NOT NULL, updated_by TEXT NOT NULL,
                    version INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL DEFAULT(strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    updated_at TEXT NOT NULL DEFAULT(strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    UNIQUE(tenant_id,order_number), UNIQUE(tenant_id,quote_id),
                    FOREIGN KEY(quote_id) REFERENCES business_quotes(quote_id)
                );
                CREATE INDEX IF NOT EXISTS idx_business_orders_tenant
                    ON business_orders(tenant_id,status,created_at DESC);
                CREATE TABLE IF NOT EXISTS business_sales_audit (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    tenant_id TEXT NOT NULL, entity_type TEXT NOT NULL, entity_id TEXT NOT NULL,
                    actor_id TEXT NOT NULL, action TEXT NOT NULL, details_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL DEFAULT(strftime('%Y-%m-%dT%H:%M:%fZ','now'))
                );
                CREATE INDEX IF NOT EXISTS idx_business_sales_audit
                    ON business_sales_audit(tenant_id,entity_type,entity_id,event_id DESC);
                CREATE TRIGGER IF NOT EXISTS business_sales_audit_no_update
                    BEFORE UPDATE ON business_sales_audit BEGIN
                    SELECT RAISE(ABORT,'business sales audit is append-only');
                END;
                CREATE TRIGGER IF NOT EXISTS business_sales_audit_no_delete
                    BEFORE DELETE ON business_sales_audit BEGIN
                    SELECT RAISE(ABORT,'business sales audit is append-only');
                END;
            """)

    @staticmethod
    def _audit(db: sqlite3.Connection, tenant: str, entity_type: str,
               entity_id: str, actor: str, action: str, details: dict[str, Any]) -> None:
        db.execute(
            """INSERT INTO business_sales_audit
               (tenant_id,entity_type,entity_id,actor_id,action,details_json)
               VALUES(?,?,?,?,?,?)""",
            (tenant, entity_type, entity_id, actor, action,
             json.dumps(details, ensure_ascii=False, sort_keys=True, separators=(",", ":"))),
        )

    @staticmethod
    def _decode(row: sqlite3.Row | None) -> dict[str, Any] | None:
        if row is None:
            return None
        result = dict(row)
        if "lines_json" in result:
            result["lines"] = json.loads(result.pop("lines_json"))
        return result

    def create_product(self, *, tenant_id: str, actor_id: str, sku: str,
                       name: str, currency_code: str, unit_price_minor: int,
                       description: str = "") -> dict[str, Any]:
        tenant = _text(tenant_id, "Tenant ID", 200)
        actor = _text(actor_id, "Actor ID", 200)
        clean_sku = _text(sku, "SKU", 80)
        clean_name = _text(name, "Product name", 200)
        desc = description.strip() if isinstance(description, str) else None
        currency = currency_code.strip().upper() if isinstance(currency_code, str) else ""
        if not _CURRENCY.fullmatch(currency):
            raise ValueError("currency_code must be a three-letter code")
        price = _money(unit_price_minor, "unit_price_minor")
        if desc is None or len(desc) > 4000:
            raise ValueError("description must be text of at most 4000 characters")
        product_id = str(uuid4())
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                db.execute(
                    """INSERT INTO business_products
                       (product_id,tenant_id,sku,name,description,currency_code,unit_price_minor,status,created_by)
                       VALUES(?,?,?,?,?,?,?,'active',?)""",
                    (product_id,tenant,clean_sku,clean_name,desc,currency,price,actor),
                )
            except sqlite3.IntegrityError as exc:
                raise ValueError("SKU already exists in this organization") from exc
            self._audit(db,tenant,"product",product_id,actor,"product_created",{"sku":clean_sku})
            row = db.execute("SELECT * FROM business_products WHERE product_id=?", (product_id,)).fetchone()
        return dict(row)

    def list_products(self, *, tenant_id: str, status: str | None = None,
                      search: str = "", limit: int = 100) -> list[dict[str, Any]]:
        if status is not None and status not in _PRODUCT_STATES:
            raise ValueError("Unsupported product status")
        if not 1 <= limit <= 200:
            raise ValueError("limit must be between 1 and 200")
        needle = search.strip()
        if len(needle) > 100:
            raise ValueError("search must be at most 100 characters")
        sql = "SELECT * FROM business_products WHERE tenant_id=?"
        args: list[Any] = [tenant_id]
        if status:
            sql += " AND status=?"; args.append(status)
        if needle:
            sql += " AND (sku LIKE ? OR name LIKE ?)"; args.extend([f"%{needle}%", f"%{needle}%"])
        sql += " ORDER BY name,sku LIMIT ?"; args.append(limit)
        with self._lock, self._connect() as db:
            rows = db.execute(sql, args).fetchall()
        return [dict(row) for row in rows]

    def set_product_status(self, *, tenant_id: str, actor_id: str, product_id: str,
                           expected_version: int, status: str) -> dict[str, Any] | None:
        if status not in _PRODUCT_STATES:
            raise ValueError("Unsupported product status")
        if isinstance(expected_version, bool) or not isinstance(expected_version, int) or expected_version < 1:
            raise ValueError("expected_version must be a positive integer")
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM business_products WHERE tenant_id=? AND product_id=?",
                             (tenant_id,product_id)).fetchone()
            if row is None:
                return None
            if row["version"] != expected_version:
                raise ValueError("Product version conflict; reload before updating")
            db.execute("""UPDATE business_products SET status=?,version=version+1,
                          updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')
                          WHERE tenant_id=? AND product_id=? AND version=?""",
                       (status,tenant_id,product_id,expected_version))
            self._audit(db,tenant_id,"product",product_id,actor_id,"product_status_changed",
                        {"from":row["status"],"to":status})
            updated = db.execute("SELECT * FROM business_products WHERE tenant_id=? AND product_id=?",
                                 (tenant_id,product_id)).fetchone()
        return dict(updated)

    def create_quote(self, *, tenant_id: str, actor_id: str, quote_number: str,
                     currency_code: str, lines: list[dict[str, Any]],
                     customer_ref: str | None = None) -> dict[str, Any]:
        tenant = _text(tenant_id,"Tenant ID",200); actor = _text(actor_id,"Actor ID",200)
        number = _text(quote_number,"Quote number",80)
        currency = currency_code.strip().upper() if isinstance(currency_code,str) else ""
        if not _CURRENCY.fullmatch(currency):
            raise ValueError("currency_code must be a three-letter code")
        customer = _text(customer_ref,"Customer reference",200) if customer_ref is not None else None
        if not isinstance(lines,list) or not 1 <= len(lines) <= 100:
            raise ValueError("A quote must contain between 1 and 100 lines")
        normalized=[]; net_total=0; tax_total=0
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            for line in lines:
                if not isinstance(line,dict):
                    raise ValueError("Quote lines must be objects")
                product_id = _text(line.get("product_id"),"Product ID",100)
                quantity = line.get("quantity")
                if isinstance(quantity,bool) or not isinstance(quantity,int) or not 1 <= quantity <= 1_000_000:
                    raise ValueError("quantity must be a positive integer")
                tax = _money(line.get("tax_minor",0),"tax_minor",allow_zero=True)
                product = db.execute(
                    "SELECT * FROM business_products WHERE tenant_id=? AND product_id=? AND status='active'",
                    (tenant,product_id)).fetchone()
                if product is None:
                    raise ValueError("Every quote line must reference an active product in this organization")
                if product["currency_code"] != currency:
                    raise ValueError("All quote products must use the quote currency")
                line_net = int(product["unit_price_minor"]) * quantity
                if line_net > _MAX or line_net + tax > _MAX:
                    raise ValueError("Quote line total exceeds the supported amount")
                net_total += line_net; tax_total += tax
                if net_total + tax_total > _MAX:
                    raise ValueError("Quote total exceeds the supported amount")
                normalized.append({"product_id":product_id,"sku":product["sku"],
                    "description":product["name"],"quantity":quantity,
                    "unit_price_minor":product["unit_price_minor"],"net_minor":line_net,"tax_minor":tax})
            quote_id=str(uuid4())
            encoded=json.dumps(normalized,ensure_ascii=False,sort_keys=True,separators=(",",":"))
            try:
                db.execute("""INSERT INTO business_quotes
                    (quote_id,tenant_id,quote_number,customer_ref,currency_code,lines_json,
                     net_minor,tax_minor,total_minor,status,created_by,updated_by)
                    VALUES(?,?,?,?,?,?,?,?,?,'draft',?,?)""",
                    (quote_id,tenant,number,customer,currency,encoded,net_total,tax_total,
                     net_total+tax_total,actor,actor))
            except sqlite3.IntegrityError as exc:
                raise ValueError("Quote number already exists in this organization") from exc
            self._audit(db,tenant,"quote",quote_id,actor,"quote_created",{"quote_number":number,"total_minor":net_total+tax_total})
            row=db.execute("SELECT * FROM business_quotes WHERE quote_id=?",(quote_id,)).fetchone()
        return self._decode(row) or {}

    def transition_quote(self, *, tenant_id: str, actor_id: str, quote_id: str,
                         expected_version: int, status: str,
                         tax_review_reference: str | None = None) -> dict[str, Any] | None:
        allowed={"sent":{"accepted","rejected","expired"},"draft":{"sent"}}
        if status not in _QUOTE_STATES:
            raise ValueError("Unsupported quote status")
        if isinstance(expected_version,bool) or not isinstance(expected_version,int) or expected_version < 1:
            raise ValueError("expected_version must be a positive integer")
        evidence = _text(tax_review_reference,"Tax review reference",1000) if tax_review_reference is not None else None
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row=db.execute("SELECT * FROM business_quotes WHERE tenant_id=? AND quote_id=?",(tenant_id,quote_id)).fetchone()
            if row is None: return None
            if row["version"] != expected_version:
                raise ValueError("Quote version conflict; reload before updating")
            if status not in allowed.get(row["status"],set()):
                raise ValueError(f"Invalid quote transition: {row['status']} -> {status}")
            if status == "sent" and not evidence:
                raise ValueError("A reviewed tax evidence reference is required before sending a quote")
            db.execute("""UPDATE business_quotes SET status=?,tax_review_reference=COALESCE(?,tax_review_reference),
                       updated_by=?,version=version+1,updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')
                       WHERE tenant_id=? AND quote_id=? AND version=?""",
                       (status,evidence,actor_id,tenant_id,quote_id,expected_version))
            self._audit(db,tenant_id,"quote",quote_id,actor_id,"quote_status_changed",
                        {"from":row["status"],"to":status,"tax_evidence_supplied":bool(evidence)})
            updated=db.execute("SELECT * FROM business_quotes WHERE tenant_id=? AND quote_id=?",(tenant_id,quote_id)).fetchone()
        return self._decode(updated)

    def list_quotes(self, *, tenant_id: str, status: str | None = None,
                    limit: int = 100) -> list[dict[str, Any]]:
        if status is not None and status not in _QUOTE_STATES:
            raise ValueError("Unsupported quote status")
        if not 1 <= limit <= 200: raise ValueError("limit must be between 1 and 200")
        with self._lock,self._connect() as db:
            if status:
                rows=db.execute("SELECT * FROM business_quotes WHERE tenant_id=? AND status=? ORDER BY created_at DESC LIMIT ?",
                                (tenant_id,status,limit)).fetchall()
            else:
                rows=db.execute("SELECT * FROM business_quotes WHERE tenant_id=? ORDER BY created_at DESC LIMIT ?",
                                (tenant_id,limit)).fetchall()
        return [self._decode(row) or {} for row in rows]

    def create_order_from_quote(self, *, tenant_id: str, actor_id: str, quote_id: str,
                                order_number: str) -> dict[str, Any] | None:
        tenant=_text(tenant_id,"Tenant ID",200); actor=_text(actor_id,"Actor ID",200)
        number=_text(order_number,"Order number",80)
        with self._lock,self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            quote=db.execute("SELECT * FROM business_quotes WHERE tenant_id=? AND quote_id=?",
                             (tenant,quote_id)).fetchone()
            if quote is None: return None
            if quote["status"] != "accepted":
                raise ValueError("Only an accepted quote can become an order")
            existing=db.execute("SELECT * FROM business_orders WHERE tenant_id=? AND quote_id=?",
                                (tenant,quote_id)).fetchone()
            if existing: return self._decode(existing)
            order_id=str(uuid4())
            try:
                db.execute("""INSERT INTO business_orders
                    (order_id,tenant_id,order_number,quote_id,customer_ref,currency_code,lines_json,
                     net_minor,tax_minor,total_minor,status,created_by,updated_by)
                    VALUES(?,?,?,?,?,?,?,?,?,?,'placed',?,?)""",
                    (order_id,tenant,number,quote_id,quote["customer_ref"],quote["currency_code"],
                     quote["lines_json"],quote["net_minor"],quote["tax_minor"],quote["total_minor"],actor,actor))
            except sqlite3.IntegrityError as exc:
                raise ValueError("Order number already exists or quote already converted") from exc
            self._audit(db,tenant,"order",order_id,actor,"order_created_from_quote",
                        {"quote_id":quote_id,"quote_number":quote["quote_number"]})
            row=db.execute("SELECT * FROM business_orders WHERE order_id=?",(order_id,)).fetchone()
        return self._decode(row)

    def transition_order(self, *, tenant_id: str, actor_id: str, order_id: str,
                         expected_version: int, status: str) -> dict[str, Any] | None:
        if isinstance(expected_version,bool) or not isinstance(expected_version,int) or expected_version < 1:
            raise ValueError("expected_version must be a positive integer")
        with self._lock,self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row=db.execute("SELECT * FROM business_orders WHERE tenant_id=? AND order_id=?",
                           (tenant_id,order_id)).fetchone()
            if row is None: return None
            if row["version"] != expected_version:
                raise ValueError("Order version conflict; reload before updating")
            if status not in _TRANSITIONS.get(row["status"],set()):
                raise ValueError(f"Invalid order transition: {row['status']} -> {status}")
            db.execute("""UPDATE business_orders SET status=?,updated_by=?,version=version+1,
                       updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')
                       WHERE tenant_id=? AND order_id=? AND version=?""",
                       (status,actor_id,tenant_id,order_id,expected_version))
            self._audit(db,tenant_id,"order",order_id,actor_id,"order_status_changed",
                        {"from":row["status"],"to":status})
            updated=db.execute("SELECT * FROM business_orders WHERE tenant_id=? AND order_id=?",
                               (tenant_id,order_id)).fetchone()
        return self._decode(updated)

    def list_orders(self, *, tenant_id: str, status: str | None = None,
                    limit: int = 100) -> list[dict[str, Any]]:
        if status is not None and status not in _ORDER_STATES:
            raise ValueError("Unsupported order status")
        if not 1 <= limit <= 200: raise ValueError("limit must be between 1 and 200")
        with self._lock,self._connect() as db:
            if status:
                rows=db.execute("SELECT * FROM business_orders WHERE tenant_id=? AND status=? ORDER BY created_at DESC LIMIT ?",
                                (tenant_id,status,limit)).fetchall()
            else:
                rows=db.execute("SELECT * FROM business_orders WHERE tenant_id=? ORDER BY created_at DESC LIMIT ?",
                                (tenant_id,limit)).fetchall()
        return [self._decode(row) or {} for row in rows]

    def audit_history(self, *, tenant_id: str, entity_type: str, entity_id: str,
                      limit: int = 100) -> list[dict[str, Any]]:
        if entity_type not in {"product","quote","order"}: raise ValueError("Unsupported sales entity type")
        if not 1 <= limit <= 500: raise ValueError("limit must be between 1 and 500")
        with self._lock,self._connect() as db:
            rows=db.execute("""SELECT * FROM business_sales_audit
                WHERE tenant_id=? AND entity_type=? AND entity_id=? ORDER BY event_id DESC LIMIT ?""",
                (tenant_id,entity_type,entity_id,limit)).fetchall()
        result=[]
        for row in rows:
            item=dict(row); item["details"]=json.loads(item.pop("details_json")); result.append(item)
        return result
