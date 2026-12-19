"""Subscription lifecycle store. Provider events must be authenticated by the caller."""
from __future__ import annotations
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock
from typing import Any
from uuid import uuid4
from worldcore.commerce_pricing import CommercePricingStore

class BillingError(ValueError):
    """Invalid billing state or event."""

def _ts(v: str, field: str) -> datetime:
    if not isinstance(v,str) or not v.strip(): raise BillingError(f"{field} must be ISO-8601")
    try: d=datetime.fromisoformat(v.replace("Z","+00:00"))
    except ValueError as e: raise BillingError(f"{field} must be ISO-8601") from e
    if d.tzinfo is None: raise BillingError(f"{field} must include timezone")
    return d.astimezone(timezone.utc)

def _id(v: str, field: str) -> str:
    if not isinstance(v,str) or not v.strip() or len(v.strip())>200: raise BillingError(f"Invalid {field}")
    return v.strip()

class CommerceBillingStore:
    """SQLite subscription state machine; does not charge cards or verify webhooks."""
    def __init__(self, pricing_store: CommercePricingStore, database_path: str|Path="data/worldcore_billing.db"):
        self.pricing_store=pricing_store; raw=str(database_path); self._lock=RLock(); self._uri=raw==":memory:"
        self.database_path=("file:worldcore_billing_"+uuid4().hex+"?mode=memory&cache=shared" if self._uri else raw)
        self._keeper=sqlite3.connect(self.database_path,timeout=10,uri=True) if self._uri else None
        if not self._uri: Path(self.database_path).expanduser().parent.mkdir(parents=True,exist_ok=True)
        with self._lock,self._connect() as db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS commerce_subscriptions(
              subscription_id TEXT PRIMARY KEY, customer_id TEXT NOT NULL, offering_id TEXT NOT NULL,
              price_id TEXT NOT NULL, currency_code TEXT NOT NULL, amount_minor INTEGER NOT NULL CHECK(amount_minor>0),
              billing_interval TEXT NOT NULL CHECK(billing_interval IN ('month','year')),
              status TEXT NOT NULL CHECK(status IN ('pending_payment','active','past_due','canceled')),
              period_start TEXT NOT NULL, period_end TEXT NOT NULL,
              cancel_at_period_end INTEGER NOT NULL DEFAULT 0 CHECK(cancel_at_period_end IN (0,1)),
              created_at TEXT NOT NULL DEFAULT(strftime('%Y-%m-%dT%H:%M:%fZ','now')),
              updated_at TEXT NOT NULL DEFAULT(strftime('%Y-%m-%dT%H:%M:%fZ','now')));
            CREATE INDEX IF NOT EXISTS idx_commerce_sub_customer ON commerce_subscriptions(customer_id,status);
            CREATE TABLE IF NOT EXISTS commerce_billing_provider_events(
              provider_event_id TEXT PRIMARY KEY, subscription_id TEXT NOT NULL, event_type TEXT NOT NULL,
              amount_minor INTEGER NOT NULL, currency_code TEXT NOT NULL, provider_payment_id TEXT NOT NULL,
              occurred_at TEXT NOT NULL, FOREIGN KEY(subscription_id) REFERENCES commerce_subscriptions(subscription_id));
            """)
    def _connect(self):
        db=sqlite3.connect(self.database_path,timeout=10,uri=self._uri); db.row_factory=sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON"); return db
    @staticmethod
    def _decode(row): return dict(row) if row is not None else None
    def create_subscription(self, *, customer_id, offering_id, country_code, currency_code,
                            billing_interval, period_start, period_end, jurisdiction_code="COUNTRY"):
        customer=_id(customer_id,"customer_id"); start=_ts(period_start,"period_start"); end=_ts(period_end,"period_end")
        if end<=start: raise BillingError("period_end must follow period_start")
        if billing_interval not in {"month","year"}: raise BillingError("Only month/year subscriptions are supported")
        currency=currency_code.strip().upper()
        price=self.pricing_store.get_active(offering_id=offering_id,country_code=country_code,
            currency_code=currency,jurisdiction_code=jurisdiction_code,at=start.isoformat())
        if price is None or price["billing_interval"]!=billing_interval:
            raise BillingError("No matching active approved recurring price")
        sid=str(uuid4())
        with self._lock,self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("""INSERT INTO commerce_subscriptions(subscription_id,customer_id,offering_id,price_id,
              currency_code,amount_minor,billing_interval,status,period_start,period_end)
              VALUES(?,?,?,?,?,?,?,'pending_payment',?,?)""",
              (sid,customer,offering_id,price["price_id"],currency,price["amount_minor"],billing_interval,start.isoformat(),end.isoformat()))
            return self._decode(db.execute("SELECT * FROM commerce_subscriptions WHERE subscription_id=?",(sid,)).fetchone())
    def record_provider_event(self, *, provider_event_id, subscription_id, event_type, amount_minor,
                              currency_code, provider_payment_id, occurred_at, next_period_end=None):
        """Call only after provider signature/account/environment verification."""
        eid=_id(provider_event_id,"provider_event_id"); sid=_id(subscription_id,"subscription_id")
        pid=_id(provider_payment_id,"provider_payment_id"); when=_ts(occurred_at,"occurred_at")
        if event_type not in {"invoice_paid","invoice_payment_failed"}: raise BillingError("Unsupported event type")
        if isinstance(amount_minor,bool) or not isinstance(amount_minor,int) or amount_minor<=0: raise BillingError("Invalid amount")
        currency=currency_code.strip().upper(); nxt=_ts(next_period_end,"next_period_end") if next_period_end else None
        if event_type=="invoice_paid" and (nxt is None or nxt<=when): raise BillingError("Paid event needs a later verified next_period_end")
        with self._lock,self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            old=db.execute("SELECT * FROM commerce_billing_provider_events WHERE provider_event_id=?",(eid,)).fetchone()
            if old:
                if (old["subscription_id"]!=sid or old["event_type"]!=event_type
                    or old["amount_minor"]!=amount_minor or old["currency_code"]!=currency
                    or old["provider_payment_id"]!=pid or old["occurred_at"]!=when.isoformat()):
                    raise BillingError("Provider event ID payload conflict")
                return self._decode(db.execute("SELECT * FROM commerce_subscriptions WHERE subscription_id=?",(sid,)).fetchone()) or {}
            row=db.execute("SELECT * FROM commerce_subscriptions WHERE subscription_id=?",(sid,)).fetchone()
            if row is None: raise KeyError("Unknown subscription")
            if row["status"]=="canceled": raise BillingError("Canceled subscription cannot accept billing events")
            if amount_minor!=row["amount_minor"] or currency!=row["currency_code"]: raise BillingError("Payment amount/currency mismatch")
            db.execute("""INSERT INTO commerce_billing_provider_events(provider_event_id,subscription_id,event_type,
              amount_minor,currency_code,provider_payment_id,occurred_at) VALUES(?,?,?,?,?,?,?)""",
              (eid,sid,event_type,amount_minor,currency,pid,when.isoformat()))
            if event_type=="invoice_paid":
                db.execute("""UPDATE commerce_subscriptions SET status='active',period_start=?,period_end=?,
                  updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE subscription_id=?""",(when.isoformat(),nxt.isoformat(),sid))
            else:
                db.execute("""UPDATE commerce_subscriptions SET status='past_due',
                  updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE subscription_id=?""",(sid,))
            return self._decode(db.execute("SELECT * FROM commerce_subscriptions WHERE subscription_id=?",(sid,)).fetchone())
    def cancel(self, subscription_id, *, at_period_end=True):
        sid=_id(subscription_id,"subscription_id")
        if not isinstance(at_period_end,bool): raise BillingError("at_period_end must be boolean")
        with self._lock,self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row=db.execute("SELECT * FROM commerce_subscriptions WHERE subscription_id=?",(sid,)).fetchone()
            if row is None: return None
            if at_period_end:
                db.execute("UPDATE commerce_subscriptions SET cancel_at_period_end=1,updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE subscription_id=?",(sid,))
            else:
                db.execute("UPDATE commerce_subscriptions SET status='canceled',cancel_at_period_end=0,updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE subscription_id=?",(sid,))
            return self._decode(db.execute("SELECT * FROM commerce_subscriptions WHERE subscription_id=?",(sid,)).fetchone())
    def get_subscription(self, subscription_id):
        sid=_id(subscription_id,"subscription_id")
        with self._lock,self._connect() as db:
            return self._decode(db.execute("SELECT * FROM commerce_subscriptions WHERE subscription_id=?",(sid,)).fetchone())
