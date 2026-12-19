"""Tenant-scoped procurement and inventory primitives for WORLD BUSINESS OS.

Stock quantities are integer base units. This module does not perform valuation,
accounting postings, supplier payments, shipping, or external ERP synchronization.
"""
from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path
from threading import RLock
from typing import Any
from uuid import uuid4

_MAX = 9_000_000_000_000_000
_CURRENCY = re.compile(r"^[A-Z]{3}$")


def _text(value: Any, field: str, maximum: int) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{field} must be text")
    value = value.strip()
    if not value or len(value) > maximum:
        raise ValueError(f"{field} must contain 1 to {maximum} characters")
    return value


def _positive(value: Any, field: str, *, zero: bool = False) -> int:
    minimum = 0 if zero else 1
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum or value > _MAX:
        raise ValueError(f"{field} must be a {'non-negative' if zero else 'positive'} integer")
    return value


class BusinessSupplyStore:
    """SQLite supply store; tenant scope is supplied by authenticated API access."""

    def __init__(self, database_path: str | Path = "data/worldcore.db") -> None:
        raw = str(database_path)
        self._lock = RLock()
        self._memory = raw == ":memory:"
        self.database_path = (
            "file:worldcore_supply_" + uuid4().hex + "?mode=memory&cache=shared"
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
                CREATE TABLE IF NOT EXISTS supply_vendors (
                    vendor_id TEXT PRIMARY KEY, tenant_id TEXT NOT NULL,
                    vendor_code TEXT NOT NULL, name TEXT NOT NULL,
                    email TEXT NOT NULL DEFAULT '', phone TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL CHECK(status IN ('active','inactive')),
                    created_by TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL DEFAULT(strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    UNIQUE(tenant_id,vendor_code)
                );
                CREATE INDEX IF NOT EXISTS idx_supply_vendors_tenant
                    ON supply_vendors(tenant_id,status,name);
                CREATE TABLE IF NOT EXISTS supply_inventory_items (
                    item_id TEXT PRIMARY KEY, tenant_id TEXT NOT NULL,
                    sku TEXT NOT NULL, name TEXT NOT NULL, unit TEXT NOT NULL,
                    reorder_point INTEGER NOT NULL DEFAULT 0 CHECK(reorder_point>=0),
                    on_hand INTEGER NOT NULL DEFAULT 0 CHECK(on_hand>=0),
                    reserved INTEGER NOT NULL DEFAULT 0 CHECK(reserved>=0 AND reserved<=on_hand),
                    status TEXT NOT NULL CHECK(status IN ('active','inactive')),
                    created_by TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL DEFAULT(strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    UNIQUE(tenant_id,sku)
                );
                CREATE INDEX IF NOT EXISTS idx_supply_inventory_tenant
                    ON supply_inventory_items(tenant_id,status,name);
                CREATE TABLE IF NOT EXISTS supply_purchase_orders (
                    purchase_order_id TEXT PRIMARY KEY, tenant_id TEXT NOT NULL,
                    order_number TEXT NOT NULL, vendor_id TEXT NOT NULL,
                    currency_code TEXT NOT NULL CHECK(length(currency_code)=3),
                    status TEXT NOT NULL CHECK(status IN ('draft','submitted','partially_received','received','cancelled')),
                    total_minor INTEGER NOT NULL CHECK(total_minor>0),
                    expected_at TEXT, created_by TEXT NOT NULL, updated_by TEXT NOT NULL,
                    version INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL DEFAULT(strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    updated_at TEXT NOT NULL DEFAULT(strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    UNIQUE(tenant_id,order_number),
                    FOREIGN KEY(vendor_id) REFERENCES supply_vendors(vendor_id)
                );
                CREATE INDEX IF NOT EXISTS idx_supply_po_tenant
                    ON supply_purchase_orders(tenant_id,status,created_at DESC);
                CREATE TABLE IF NOT EXISTS supply_purchase_order_lines (
                    line_id TEXT PRIMARY KEY, tenant_id TEXT NOT NULL,
                    purchase_order_id TEXT NOT NULL REFERENCES supply_purchase_orders(purchase_order_id),
                    item_id TEXT NOT NULL REFERENCES supply_inventory_items(item_id),
                    ordered_quantity INTEGER NOT NULL CHECK(ordered_quantity>0),
                    received_quantity INTEGER NOT NULL DEFAULT 0 CHECK(received_quantity>=0 AND received_quantity<=ordered_quantity),
                    unit_cost_minor INTEGER NOT NULL CHECK(unit_cost_minor>0),
                    line_total_minor INTEGER NOT NULL CHECK(line_total_minor>0),
                    UNIQUE(purchase_order_id,item_id)
                );
                CREATE INDEX IF NOT EXISTS idx_supply_po_lines
                    ON supply_purchase_order_lines(tenant_id,purchase_order_id);
                CREATE TABLE IF NOT EXISTS supply_receipts (
                    receipt_id TEXT PRIMARY KEY, tenant_id TEXT NOT NULL,
                    purchase_order_id TEXT NOT NULL, receipt_reference TEXT NOT NULL,
                    details_json TEXT NOT NULL,
                    created_by TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT(strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    UNIQUE(tenant_id,purchase_order_id,receipt_reference)
                );
                CREATE TRIGGER IF NOT EXISTS supply_receipts_no_update
                    BEFORE UPDATE ON supply_receipts BEGIN
                    SELECT RAISE(ABORT,'receipt idempotency records are immutable');
                END;
                CREATE TRIGGER IF NOT EXISTS supply_receipts_no_delete
                    BEFORE DELETE ON supply_receipts BEGIN
                    SELECT RAISE(ABORT,'receipt idempotency records are immutable');
                END;
                CREATE TABLE IF NOT EXISTS supply_stock_reservations (
                    reservation_id TEXT PRIMARY KEY, tenant_id TEXT NOT NULL,
                    item_id TEXT NOT NULL REFERENCES supply_inventory_items(item_id),
                    reference TEXT NOT NULL, quantity INTEGER NOT NULL CHECK(quantity>0),
                    status TEXT NOT NULL CHECK(status IN ('active','released','fulfilled')),
                    created_by TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT(strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    UNIQUE(tenant_id,item_id,reference)
                );
                CREATE INDEX IF NOT EXISTS idx_supply_reservations
                    ON supply_stock_reservations(tenant_id,item_id,status);
                CREATE TABLE IF NOT EXISTS supply_stock_movements (
                    movement_id INTEGER PRIMARY KEY AUTOINCREMENT, tenant_id TEXT NOT NULL,
                    item_id TEXT NOT NULL, movement_type TEXT NOT NULL,
                    quantity_delta INTEGER NOT NULL CHECK(quantity_delta<>0),
                    source_type TEXT NOT NULL, source_id TEXT NOT NULL,
                    actor_id TEXT NOT NULL, details_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL DEFAULT(strftime('%Y-%m-%dT%H:%M:%fZ','now'))
                );
                CREATE INDEX IF NOT EXISTS idx_supply_movements
                    ON supply_stock_movements(tenant_id,item_id,movement_id DESC);
                CREATE TABLE IF NOT EXISTS supply_audit_events (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT, tenant_id TEXT NOT NULL,
                    entity_type TEXT NOT NULL, entity_id TEXT NOT NULL,
                    actor_id TEXT NOT NULL, action TEXT NOT NULL,
                    details_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL DEFAULT(strftime('%Y-%m-%dT%H:%M:%fZ','now'))
                );
                CREATE INDEX IF NOT EXISTS idx_supply_audit
                    ON supply_audit_events(tenant_id,entity_type,entity_id,event_id DESC);
                CREATE TRIGGER IF NOT EXISTS supply_audit_no_update
                    BEFORE UPDATE ON supply_audit_events BEGIN
                    SELECT RAISE(ABORT,'supply audit is append-only');
                END;
                CREATE TRIGGER IF NOT EXISTS supply_audit_no_delete
                    BEFORE DELETE ON supply_audit_events BEGIN
                    SELECT RAISE(ABORT,'supply audit is append-only');
                END;
                CREATE TRIGGER IF NOT EXISTS supply_movements_no_update
                    BEFORE UPDATE ON supply_stock_movements BEGIN
                    SELECT RAISE(ABORT,'stock movements are append-only');
                END;
                CREATE TRIGGER IF NOT EXISTS supply_movements_no_delete
                    BEFORE DELETE ON supply_stock_movements BEGIN
                    SELECT RAISE(ABORT,'stock movements are append-only');
                END;
            """)

    @staticmethod
    def _audit(db: sqlite3.Connection, tenant: str, kind: str, entity: str,
               actor: str, action: str, details: dict[str, Any]) -> None:
        db.execute(
            """INSERT INTO supply_audit_events
               (tenant_id,entity_type,entity_id,actor_id,action,details_json)
               VALUES(?,?,?,?,?,?)""",
            (tenant,kind,entity,actor,action,
             json.dumps(details,ensure_ascii=False,sort_keys=True,separators=(",",":"))),
        )

    @staticmethod
    def _decode(row: sqlite3.Row | None) -> dict[str, Any] | None:
        return dict(row) if row is not None else None

    def create_vendor(self, *, tenant_id: str, actor_id: str, vendor_code: str,
                      name: str, email: str = "", phone: str = "") -> dict[str, Any]:
        tenant=_text(tenant_id,"Tenant ID",200); actor=_text(actor_id,"Actor ID",200)
        code=_text(vendor_code,"Vendor code",80); label=_text(name,"Vendor name",200)
        mail=email.strip() if isinstance(email,str) else None
        tel=phone.strip() if isinstance(phone,str) else None
        if mail is None or len(mail)>254 or tel is None or len(tel)>60:
            raise ValueError("Invalid vendor contact fields")
        vendor_id=str(uuid4())
        with self._lock,self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                db.execute("""INSERT INTO supply_vendors
                    (vendor_id,tenant_id,vendor_code,name,email,phone,status,created_by)
                    VALUES(?,?,?,?,?,?,'active',?)""",
                    (vendor_id,tenant,code,label,mail,tel,actor))
            except sqlite3.IntegrityError as exc:
                raise ValueError("Vendor code already exists in this organization") from exc
            self._audit(db,tenant,"vendor",vendor_id,actor,"vendor_created",{"vendor_code":code})
            row=db.execute("SELECT * FROM supply_vendors WHERE vendor_id=?",(vendor_id,)).fetchone()
        return dict(row)

    def list_vendors(self, *, tenant_id: str, status: str | None = None,
                     limit: int = 100) -> list[dict[str, Any]]:
        if status not in (None,"active","inactive"): raise ValueError("Unsupported vendor status")
        if not 1<=limit<=200: raise ValueError("limit must be between 1 and 200")
        sql="SELECT * FROM supply_vendors WHERE tenant_id=?"; args=[tenant_id]
        if status: sql+=" AND status=?"; args.append(status)
        sql+=" ORDER BY name LIMIT ?"; args.append(limit)
        with self._lock,self._connect() as db: rows=db.execute(sql,args).fetchall()
        return [dict(row) for row in rows]

    def create_inventory_item(self, *, tenant_id: str, actor_id: str, sku: str,
                              name: str, unit: str, reorder_point: int = 0) -> dict[str, Any]:
        tenant=_text(tenant_id,"Tenant ID",200); actor=_text(actor_id,"Actor ID",200)
        code=_text(sku,"SKU",80); label=_text(name,"Item name",200); measure=_text(unit,"Unit",24)
        reorder=_positive(reorder_point,"reorder_point",zero=True)
        item_id=str(uuid4())
        with self._lock,self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                db.execute("""INSERT INTO supply_inventory_items
                    (item_id,tenant_id,sku,name,unit,reorder_point,status,created_by)
                    VALUES(?,?,?,?,?,?,'active',?)""",
                    (item_id,tenant,code,label,measure,reorder,actor))
            except sqlite3.IntegrityError as exc:
                raise ValueError("Inventory SKU already exists in this organization") from exc
            self._audit(db,tenant,"inventory_item",item_id,actor,"inventory_item_created",{"sku":code})
            row=db.execute("SELECT * FROM supply_inventory_items WHERE item_id=?",(item_id,)).fetchone()
        return dict(row)

    def list_inventory(self, *, tenant_id: str, status: str | None = None,
                       low_stock_only: bool = False, limit: int = 100) -> list[dict[str, Any]]:
        if status not in (None,"active","inactive"): raise ValueError("Unsupported inventory status")
        if not 1<=limit<=200: raise ValueError("limit must be between 1 and 200")
        sql="""SELECT *,on_hand-reserved AS available,
               CASE WHEN on_hand-reserved<=reorder_point THEN 1 ELSE 0 END AS below_reorder_point
               FROM supply_inventory_items WHERE tenant_id=?"""
        args: list[Any]=[tenant_id]
        if status: sql+=" AND status=?"; args.append(status)
        if low_stock_only: sql+=" AND on_hand-reserved<=reorder_point"
        sql+=" ORDER BY name LIMIT ?"; args.append(limit)
        with self._lock,self._connect() as db: rows=db.execute(sql,args).fetchall()
        return [dict(row) for row in rows]

    def create_purchase_order(self, *, tenant_id: str, actor_id: str, order_number: str,
                              vendor_id: str, currency_code: str,
                              lines: list[dict[str, Any]], expected_at: str | None = None) -> dict[str, Any]:
        tenant=_text(tenant_id,"Tenant ID",200); actor=_text(actor_id,"Actor ID",200)
        number=_text(order_number,"Order number",80); vendor=_text(vendor_id,"Vendor ID",100)
        currency=currency_code.strip().upper() if isinstance(currency_code,str) else ""
        if not _CURRENCY.fullmatch(currency): raise ValueError("currency_code must be a three-letter code")
        if expected_at is not None:
            expected_at=_text(expected_at,"expected_at",40)
            if len(expected_at)<20 or "T" not in expected_at: raise ValueError("expected_at must be an ISO timestamp with timezone")
            from datetime import datetime
            try: parsed=datetime.fromisoformat(expected_at.replace("Z","+00:00"))
            except ValueError as exc: raise ValueError("expected_at must be an ISO timestamp") from exc
            if parsed.tzinfo is None or parsed.utcoffset() is None: raise ValueError("expected_at must include a timezone")
            expected_at=parsed.astimezone(__import__("datetime").timezone.utc).isoformat(timespec="microseconds").replace("+00:00","Z")
        if not isinstance(lines,list) or not 1<=len(lines)<=100: raise ValueError("Purchase order requires 1 to 100 lines")
        po_id=str(uuid4()); normalized=[]; total=0
        with self._lock,self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            vendor_row=db.execute("SELECT * FROM supply_vendors WHERE tenant_id=? AND vendor_id=? AND status='active'",
                                  (tenant,vendor)).fetchone()
            if vendor_row is None: raise ValueError("Active vendor not found in this organization")
            for line in lines:
                if not isinstance(line,dict): raise ValueError("Purchase order lines must be objects")
                item_id=_text(line.get("item_id"),"Inventory item ID",100)
                qty=_positive(line.get("quantity"),"quantity")
                cost=_positive(line.get("unit_cost_minor"),"unit_cost_minor")
                item=db.execute("SELECT * FROM supply_inventory_items WHERE tenant_id=? AND item_id=? AND status='active'",
                                (tenant,item_id)).fetchone()
                if item is None: raise ValueError("Active inventory item not found in this organization")
                if any(x["item_id"]==item_id for x in normalized): raise ValueError("Duplicate item in purchase order")
                line_total=qty*cost
                if line_total>_MAX or total+line_total>_MAX: raise ValueError("Purchase order total exceeds supported amount")
                total+=line_total
                normalized.append({"item_id":item_id,"quantity":qty,"unit_cost_minor":cost,"line_total_minor":line_total})
            try:
                db.execute("""INSERT INTO supply_purchase_orders
                    (purchase_order_id,tenant_id,order_number,vendor_id,currency_code,status,total_minor,
                     expected_at,created_by,updated_by)
                    VALUES(?,?,?,?,?,'draft',?,?,?,?)""",
                    (po_id,tenant,number,vendor,currency,total,expected_at,actor,actor))
            except sqlite3.IntegrityError as exc: raise ValueError("Purchase order number already exists") from exc
            for line in normalized:
                db.execute("""INSERT INTO supply_purchase_order_lines
                    (line_id,tenant_id,purchase_order_id,item_id,ordered_quantity,unit_cost_minor,line_total_minor)
                    VALUES(?,?,?,?,?,?,?)""",
                    (str(uuid4()),tenant,po_id,line["item_id"],line["quantity"],line["unit_cost_minor"],line["line_total_minor"]))
            self._audit(db,tenant,"purchase_order",po_id,actor,"purchase_order_created",
                        {"order_number":number,"total_minor":total,"line_count":len(normalized)})
            row=db.execute("SELECT * FROM supply_purchase_orders WHERE purchase_order_id=?",(po_id,)).fetchone()
            lines_rows=db.execute("SELECT * FROM supply_purchase_order_lines WHERE purchase_order_id=?",(po_id,)).fetchall()
        result=dict(row); result["lines"]=[dict(x) for x in lines_rows]
        return result

    def list_purchase_orders(self, *, tenant_id: str, status: str | None = None,
                             limit: int = 100) -> list[dict[str, Any]]:
        allowed={"draft","submitted","partially_received","received","cancelled"}
        if status is not None and status not in allowed: raise ValueError("Unsupported purchase order status")
        if not 1<=limit<=200: raise ValueError("limit must be between 1 and 200")
        sql="SELECT * FROM supply_purchase_orders WHERE tenant_id=?"; args=[tenant_id]
        if status: sql+=" AND status=?"; args.append(status)
        sql+=" ORDER BY created_at DESC LIMIT ?"; args.append(limit)
        with self._lock,self._connect() as db:
            rows=db.execute(sql,args).fetchall(); result=[]
            for row in rows:
                item=dict(row)
                item["lines"]=[dict(x) for x in db.execute(
                    "SELECT * FROM supply_purchase_order_lines WHERE tenant_id=? AND purchase_order_id=?",
                    (tenant_id,row["purchase_order_id"])).fetchall()]
                result.append(item)
        return result

    def transition_purchase_order(self, *, tenant_id: str, actor_id: str,
                                  purchase_order_id: str, expected_version: int,
                                  status: str) -> dict[str, Any] | None:
        transitions={"draft":{"submitted","cancelled"},"submitted":{"cancelled"},
                     "partially_received":{"cancelled"},"received":set(),"cancelled":set()}
        if isinstance(expected_version,bool) or not isinstance(expected_version,int) or expected_version<1:
            raise ValueError("expected_version must be a positive integer")
        with self._lock,self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row=db.execute("SELECT * FROM supply_purchase_orders WHERE tenant_id=? AND purchase_order_id=?",
                           (tenant_id,purchase_order_id)).fetchone()
            if row is None: return None
            if row["version"]!=expected_version: raise ValueError("Purchase order version conflict")
            if status not in transitions.get(row["status"],set()):
                raise ValueError(f"Invalid purchase order transition: {row['status']} -> {status}")
            db.execute("""UPDATE supply_purchase_orders SET status=?,updated_by=?,version=version+1,
                updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')
                WHERE tenant_id=? AND purchase_order_id=? AND version=?""",
                (status,actor_id,tenant_id,purchase_order_id,expected_version))
            self._audit(db,tenant_id,"purchase_order",purchase_order_id,actor_id,
                        "purchase_order_status_changed",{"from":row["status"],"to":status})
            updated=db.execute("SELECT * FROM supply_purchase_orders WHERE purchase_order_id=?",(purchase_order_id,)).fetchone()
            lines=[dict(x) for x in db.execute("SELECT * FROM supply_purchase_order_lines WHERE tenant_id=? AND purchase_order_id=?",
                                               (tenant_id,purchase_order_id)).fetchall()]
        result=dict(updated); result["lines"]=lines
        return result

    def receive_purchase_order(self, *, tenant_id: str, actor_id: str,
                               purchase_order_id: str, receipt_reference: str,
                               receipts: list[dict[str, Any]]) -> dict[str, Any] | None:
        actor=_text(actor_id,"Actor ID",200)
        reference=_text(receipt_reference,"Receipt reference",120)
        if not isinstance(receipts,list) or not 1<=len(receipts)<=100:
            raise ValueError("A receipt must contain 1 to 100 line quantities")
        with self._lock,self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            po=db.execute("SELECT * FROM supply_purchase_orders WHERE tenant_id=? AND purchase_order_id=?",
                          (tenant_id,purchase_order_id)).fetchone()
            if po is None: return None
            prior=db.execute("""SELECT receipt_id,details_json FROM supply_receipts
                WHERE tenant_id=? AND purchase_order_id=? AND receipt_reference=?""",
                (tenant_id,purchase_order_id,reference)).fetchone()
            if prior is not None:
                submitted_payload=json.dumps(receipts,sort_keys=True,separators=(",",":"))
                if prior["details_json"] != submitted_payload:
                    raise ValueError("Receipt reference was already used with a different payload")
                current=db.execute("SELECT * FROM supply_purchase_orders WHERE tenant_id=? AND purchase_order_id=?",
                                   (tenant_id,purchase_order_id)).fetchone()
                current_lines=[dict(x) for x in db.execute(
                    "SELECT * FROM supply_purchase_order_lines WHERE tenant_id=? AND purchase_order_id=?",
                    (tenant_id,purchase_order_id)).fetchall()]
                result=dict(current); result["lines"]=current_lines; result["receipt_replayed"]=True
                return result
            if po["status"] not in {"submitted","partially_received"}:
                raise ValueError("Only submitted purchase orders can receive stock")
            seen=set()
            for receipt in receipts:
                if not isinstance(receipt,dict): raise ValueError("Receipt lines must be objects")
                line_id=_text(receipt.get("line_id"),"Purchase order line ID",100)
                quantity=_positive(receipt.get("quantity"),"received quantity")
                if line_id in seen: raise ValueError("Duplicate receipt line")
                seen.add(line_id)
                line=db.execute("""SELECT * FROM supply_purchase_order_lines
                    WHERE tenant_id=? AND purchase_order_id=? AND line_id=?""",
                    (tenant_id,purchase_order_id,line_id)).fetchone()
                if line is None: raise ValueError("Receipt line does not belong to this purchase order")
                remaining=line["ordered_quantity"]-line["received_quantity"]
                if quantity>remaining: raise ValueError("Received quantity exceeds outstanding purchase quantity")
                item=db.execute("SELECT * FROM supply_inventory_items WHERE tenant_id=? AND item_id=?",
                                (tenant_id,line["item_id"])).fetchone()
                if item is None: raise ValueError("Inventory item is missing")
                if item["on_hand"] > _MAX - quantity:
                    raise ValueError("Received stock exceeds the supported inventory quantity")
                db.execute("""UPDATE supply_purchase_order_lines SET received_quantity=received_quantity+?
                    WHERE line_id=? AND tenant_id=?""",(quantity,line_id,tenant_id))
                db.execute("""UPDATE supply_inventory_items SET on_hand=on_hand+?,version=version+1
                    WHERE tenant_id=? AND item_id=?""",(quantity,tenant_id,line["item_id"]))
                db.execute("""INSERT INTO supply_stock_movements
                    (tenant_id,item_id,movement_type,quantity_delta,source_type,source_id,actor_id,details_json)
                    VALUES(?,?,'purchase_receipt',?,'purchase_order',?,?,?)""",
                    (tenant_id,line["item_id"],quantity,purchase_order_id,actor,
                     json.dumps({"purchase_order_line_id":line_id},separators=(",",":"))))
            db.execute("""INSERT INTO supply_receipts
                (receipt_id,tenant_id,purchase_order_id,receipt_reference,details_json,created_by)
                VALUES(?,?,?,?,?,?)""",
                (str(uuid4()),tenant_id,purchase_order_id,reference,
                 json.dumps(receipts,sort_keys=True,separators=(",",":")),actor))
            counts=db.execute("""SELECT SUM(ordered_quantity) AS ordered,SUM(received_quantity) AS received
                FROM supply_purchase_order_lines WHERE tenant_id=? AND purchase_order_id=?""",
                (tenant_id,purchase_order_id)).fetchone()
            new_status="received" if counts["ordered"]==counts["received"] else "partially_received"
            db.execute("""UPDATE supply_purchase_orders SET status=?,updated_by=?,version=version+1,
                updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')
                WHERE tenant_id=? AND purchase_order_id=?""",
                (new_status,actor,tenant_id,purchase_order_id))
            self._audit(db,tenant_id,"purchase_order",purchase_order_id,actor,"purchase_order_stock_received",
                        {"received_quantities":len(receipts),"status":new_status})
            updated=db.execute("SELECT * FROM supply_purchase_orders WHERE purchase_order_id=?",(purchase_order_id,)).fetchone()
            lines=[dict(x) for x in db.execute("SELECT * FROM supply_purchase_order_lines WHERE tenant_id=? AND purchase_order_id=?",
                                               (tenant_id,purchase_order_id)).fetchall()]
        result=dict(updated); result["lines"]=lines
        return result

    def adjust_stock(self, *, tenant_id: str, actor_id: str, item_id: str,
                    expected_version: int, quantity_delta: int, reason: str) -> dict[str, Any] | None:
        tenant=_text(tenant_id,"Tenant ID",200); actor=_text(actor_id,"Actor ID",200)
        item_key=_text(item_id,"Inventory item ID",100); explanation=_text(reason,"Adjustment reason",500)
        if isinstance(expected_version,bool) or not isinstance(expected_version,int) or expected_version<1:
            raise ValueError("expected_version must be a positive integer")
        if isinstance(quantity_delta,bool) or not isinstance(quantity_delta,int) or quantity_delta==0 or abs(quantity_delta)>_MAX:
            raise ValueError("quantity_delta must be a non-zero integer within the supported range")
        adjustment_id=str(uuid4())
        with self._lock,self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            item=db.execute("SELECT * FROM supply_inventory_items WHERE tenant_id=? AND item_id=?",
                            (tenant,item_key)).fetchone()
            if item is None: return None
            if item["version"]!=expected_version:
                raise ValueError("Inventory version conflict; reload before adjusting stock")
            new_on_hand=item["on_hand"]+quantity_delta
            if new_on_hand<item["reserved"]:
                raise ValueError("Adjustment cannot reduce stock below active reservations")
            if new_on_hand<0 or new_on_hand>_MAX:
                raise ValueError("Adjustment would exceed supported inventory quantity")
            db.execute("""UPDATE supply_inventory_items SET on_hand=?,version=version+1
                WHERE tenant_id=? AND item_id=? AND version=?""",
                (new_on_hand,tenant,item_key,expected_version))
            db.execute("""INSERT INTO supply_stock_movements
                (tenant_id,item_id,movement_type,quantity_delta,source_type,source_id,actor_id,details_json)
                VALUES(?,?,'manual_adjustment',?,'adjustment',?,?,?)""",
                (tenant,item_key,quantity_delta,adjustment_id,actor,
                 json.dumps({"reason":explanation},ensure_ascii=False,sort_keys=True,separators=(",",":"))))
            self._audit(db,tenant,"inventory_item",item_key,actor,"stock_adjusted",
                        {"quantity_delta":quantity_delta,"reason":explanation,"adjustment_id":adjustment_id})
            updated=db.execute("""SELECT *,on_hand-reserved AS available,
                CASE WHEN on_hand-reserved<=reorder_point THEN 1 ELSE 0 END AS below_reorder_point
                FROM supply_inventory_items WHERE tenant_id=? AND item_id=?""",(tenant,item_key)).fetchone()
        return dict(updated)

    def reserve_stock(self, *, tenant_id: str, actor_id: str, item_id: str,
                      reference: str, quantity: int) -> dict[str, Any]:
        tenant=_text(tenant_id,"Tenant ID",200); actor=_text(actor_id,"Actor ID",200)
        item_key=_text(item_id,"Inventory item ID",100); ref=_text(reference,"Reservation reference",120)
        qty=_positive(quantity,"quantity")
        reservation_id=str(uuid4())
        with self._lock,self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            item=db.execute("""SELECT * FROM supply_inventory_items
                WHERE tenant_id=? AND item_id=? AND status='active'""",(tenant,item_key)).fetchone()
            if item is None: raise ValueError("Active inventory item not found")
            if item["on_hand"]-item["reserved"]<qty: raise ValueError("Insufficient available stock")
            try:
                db.execute("""INSERT INTO supply_stock_reservations
                    (reservation_id,tenant_id,item_id,reference,quantity,status,created_by)
                    VALUES(?,?,?,?,?,'active',?)""",(reservation_id,tenant,item_key,ref,qty,actor))
            except sqlite3.IntegrityError as exc: raise ValueError("Reservation reference already exists for this item") from exc
            db.execute("UPDATE supply_inventory_items SET reserved=reserved+?,version=version+1 WHERE tenant_id=? AND item_id=?",
                       (qty,tenant,item_key))
            self._audit(db,tenant,"reservation",reservation_id,actor,"stock_reserved",
                        {"item_id":item_key,"quantity":qty,"reference":ref})
            row=db.execute("SELECT * FROM supply_stock_reservations WHERE reservation_id=?",(reservation_id,)).fetchone()
        return dict(row)

    def release_reservation(self, *, tenant_id: str, actor_id: str,
                            reservation_id: str, fulfill: bool = False) -> dict[str, Any] | None:
        actor=_text(actor_id,"Actor ID",200)
        with self._lock,self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            reservation=db.execute("""SELECT * FROM supply_stock_reservations
                WHERE tenant_id=? AND reservation_id=?""",(tenant_id,reservation_id)).fetchone()
            if reservation is None: return None
            if reservation["status"]!="active": raise ValueError("Only active reservations can be released or fulfilled")
            item=db.execute("SELECT * FROM supply_inventory_items WHERE tenant_id=? AND item_id=?",
                            (tenant_id,reservation["item_id"])).fetchone()
            if item is None or item["reserved"]<reservation["quantity"]:
                raise ValueError("Inventory reservation invariant is broken")
            if fulfill and item["on_hand"]<reservation["quantity"]:
                raise ValueError("Insufficient physical stock to fulfill reservation")
            new_status="fulfilled" if fulfill else "released"
            if fulfill:
                db.execute("""UPDATE supply_inventory_items SET reserved=reserved-?,on_hand=on_hand-?,version=version+1
                    WHERE tenant_id=? AND item_id=?""",
                    (reservation["quantity"],reservation["quantity"],tenant_id,reservation["item_id"]))
                db.execute("""INSERT INTO supply_stock_movements
                    (tenant_id,item_id,movement_type,quantity_delta,source_type,source_id,actor_id,details_json)
                    VALUES(?,?,'reservation_fulfilled',?,'reservation',?,?, '{}')""",
                    (tenant_id,reservation["item_id"],-reservation["quantity"],reservation_id,actor))
            else:
                db.execute("UPDATE supply_inventory_items SET reserved=reserved-?,version=version+1 WHERE tenant_id=? AND item_id=?",
                           (reservation["quantity"],tenant_id,reservation["item_id"]))
            db.execute("UPDATE supply_stock_reservations SET status=? WHERE tenant_id=? AND reservation_id=?",
                       (new_status,tenant_id,reservation_id))
            self._audit(db,tenant_id,"reservation",reservation_id,actor,"stock_"+new_status,
                        {"item_id":reservation["item_id"],"quantity":reservation["quantity"]})
            updated=db.execute("SELECT * FROM supply_stock_reservations WHERE reservation_id=?",(reservation_id,)).fetchone()
        return dict(updated)

    def stock_movements(self, *, tenant_id: str, item_id: str,
                        limit: int = 100) -> list[dict[str, Any]]:
        if not 1<=limit<=500: raise ValueError("limit must be between 1 and 500")
        with self._lock,self._connect() as db:
            rows=db.execute("""SELECT * FROM supply_stock_movements
                WHERE tenant_id=? AND item_id=? ORDER BY movement_id DESC LIMIT ?""",
                (tenant_id,item_id,limit)).fetchall()
        return [dict(row) for row in rows]

    def audit_history(self, *, tenant_id: str, entity_type: str, entity_id: str,
                      limit: int = 100) -> list[dict[str, Any]]:
        if entity_type not in {"vendor","inventory_item","purchase_order","reservation"}:
            raise ValueError("Unsupported supply entity type")
        if not 1<=limit<=500: raise ValueError("limit must be between 1 and 500")
        with self._lock,self._connect() as db:
            rows=db.execute("""SELECT * FROM supply_audit_events
                WHERE tenant_id=? AND entity_type=? AND entity_id=? ORDER BY event_id DESC LIMIT ?""",
                (tenant_id,entity_type,entity_id,limit)).fetchall()
        result=[]
        for row in rows:
            item=dict(row); item["details"]=json.loads(item.pop("details_json")); result.append(item)
        return result
