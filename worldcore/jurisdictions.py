"""Versioned jurisdiction metadata registry; not legal advice or a compliance decision."""
from __future__ import annotations
import json, re, sqlite3
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from threading import RLock
from typing import Any, Literal
from uuid import uuid4

_STATUS = {"unverified", "reviewed", "active", "retired"}
_CAP = {"unknown", "available", "unavailable", "not_configured", "configured"}
_COUNTRY = re.compile(r"^[A-Z]{2}$")
_CURRENCY = re.compile(r"^[A-Z]{3}$")
_LOCALE = re.compile(r"^[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})*$")

@dataclass(frozen=True)
class JurisdictionProfile:
    country_code: str
    jurisdiction_code: str
    version: int
    display_name: str
    status: Literal["unverified", "reviewed", "active", "retired"] = "unverified"
    locales: tuple[str, ...] = ()
    currencies: tuple[str, ...] = ()
    sales_status: str = "unknown"
    payment_status: str = "unknown"
    tax_status: str = "not_configured"
    data_residency_status: str = "unknown"
    effective_from: str | None = None
    effective_until: str | None = None
    source_reference: str | None = None
    notes: str | None = None

class JurisdictionRegistry:
    """Immutable versioned country and subnational metadata in SQLite."""
    def __init__(self, database_path: str | Path = "data/worldcore.db") -> None:
        self.database_path = str(database_path)
        self._lock = RLock()
        self._memory_connection = None
        if self.database_path == ":memory:":
            self._memory_connection = sqlite3.connect(":memory:", timeout=10)
            self._memory_connection.row_factory = sqlite3.Row
        else:
            Path(self.database_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        with self._lock, self._connect() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS jurisdiction_profiles (
                profile_id TEXT PRIMARY KEY, country_code TEXT NOT NULL,
                jurisdiction_code TEXT NOT NULL, version INTEGER NOT NULL CHECK(version > 0),
                display_name TEXT NOT NULL, status TEXT NOT NULL,
                locales_json TEXT NOT NULL, currencies_json TEXT NOT NULL,
                sales_status TEXT NOT NULL, payment_status TEXT NOT NULL,
                tax_status TEXT NOT NULL, data_residency_status TEXT NOT NULL,
                effective_from TEXT, effective_until TEXT, source_reference TEXT, notes TEXT,
                created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                UNIQUE(country_code,jurisdiction_code,version))""")
            db.execute("""CREATE INDEX IF NOT EXISTS idx_jurisdiction_lookup
                ON jurisdiction_profiles(country_code,jurisdiction_code,version DESC)""")

    def _connect(self):
        if self._memory_connection is not None:
            return self._memory_connection
        db = sqlite3.connect(self.database_path, timeout=10)
        db.row_factory = sqlite3.Row
        return db

    @staticmethod
    def _validate(p: JurisdictionProfile) -> JurisdictionProfile:
        country, code, name = p.country_code.strip().upper(), p.jurisdiction_code.strip().upper(), p.display_name.strip()
        if not _COUNTRY.fullmatch(country): raise ValueError("country_code must be a two-letter code")
        if code != "COUNTRY" and not re.fullmatch(r"[A-Z]{2}-[A-Z0-9]{1,6}", code):
            raise ValueError("subnational jurisdiction_code must use ISO 3166-2 form")
        if code != "COUNTRY" and not code.startswith(country + "-"):
            raise ValueError("subnational jurisdiction country prefix does not match country_code")
        if not name or len(name) > 160: raise ValueError("display_name must contain 1 to 160 characters")
        if p.version < 1: raise ValueError("version must be positive")
        if p.status not in _STATUS: raise ValueError("unsupported status")
        if any(not _LOCALE.fullmatch(x) for x in p.locales): raise ValueError("invalid locale")
        if any(not _CURRENCY.fullmatch(x) for x in p.currencies): raise ValueError("invalid currency")
        if any(getattr(p, f) not in _CAP for f in ("sales_status","payment_status","tax_status","data_residency_status")):
            raise ValueError("unsupported capability status")
        for value in (p.effective_from, p.effective_until):
            if value:
                try: datetime.fromisoformat(value.replace("Z","+00:00"))
                except ValueError as exc: raise ValueError("validity values must be ISO-8601 timestamps") from exc
        if p.effective_from and p.effective_until:
            start=datetime.fromisoformat(p.effective_from.replace("Z","+00:00"))
            end=datetime.fromisoformat(p.effective_until.replace("Z","+00:00"))
            if end <= start: raise ValueError("effective_until must be later than effective_from")
        if p.source_reference is not None and len(p.source_reference)>1000: raise ValueError("source_reference too long")
        if p.notes is not None and len(p.notes)>4000: raise ValueError("notes too long")
        return JurisdictionProfile(country,code,p.version,name,p.status,tuple(p.locales),
            tuple(x.upper() for x in p.currencies),p.sales_status,p.payment_status,p.tax_status,
            p.data_residency_status,p.effective_from,p.effective_until,p.source_reference,p.notes)

    @staticmethod
    def _decode(row):
        if row is None: return None
        result=dict(row)
        result["locales"]=json.loads(result.pop("locales_json"))
        result["currencies"]=json.loads(result.pop("currencies_json"))
        return result

    def register(self, profile: JurisdictionProfile) -> dict[str, Any]:
        p=self._validate(profile); pid=str(uuid4())
        with self._lock, self._connect() as db:
            latest=db.execute("SELECT MAX(version) v FROM jurisdiction_profiles WHERE country_code=? AND jurisdiction_code=?",(p.country_code,p.jurisdiction_code)).fetchone()["v"]
            if latest is not None and p.version<=latest: raise ValueError("version must exceed latest version")
            db.execute("""INSERT INTO jurisdiction_profiles
                (profile_id,country_code,jurisdiction_code,version,display_name,status,locales_json,currencies_json,
                 sales_status,payment_status,tax_status,data_residency_status,effective_from,effective_until,source_reference,notes)
                 VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (pid,p.country_code,p.jurisdiction_code,p.version,p.display_name,p.status,json.dumps(p.locales),
                 json.dumps(p.currencies),p.sales_status,p.payment_status,p.tax_status,p.data_residency_status,
                 p.effective_from,p.effective_until,p.source_reference,p.notes))
            return self._decode(db.execute("SELECT * FROM jurisdiction_profiles WHERE profile_id=?",(pid,)).fetchone())

    def get(self,country_code: str,jurisdiction_code: str="COUNTRY",version: int|None=None):
        with self._lock,self._connect() as db:
            if version is None:
                row=db.execute("""SELECT * FROM jurisdiction_profiles WHERE country_code=? AND jurisdiction_code=? ORDER BY version DESC LIMIT 1""",(country_code.strip().upper(),jurisdiction_code.strip().upper())).fetchone()
            else:
                row=db.execute("""SELECT * FROM jurisdiction_profiles WHERE country_code=? AND jurisdiction_code=? AND version=?""",(country_code.strip().upper(),jurisdiction_code.strip().upper(),version)).fetchone()
        return self._decode(row)

    def list_profiles(self,*,country_code: str|None=None,include_retired: bool=False):
        clauses=["p.version=(SELECT MAX(x.version) FROM jurisdiction_profiles x WHERE x.country_code=p.country_code AND x.jurisdiction_code=p.jurisdiction_code)"]
        params=[]
        if country_code: clauses.append("p.country_code=?"); params.append(country_code.strip().upper())
        if not include_retired: clauses.append("p.status != 'retired'")
        with self._lock,self._connect() as db:
            rows=db.execute("SELECT p.* FROM jurisdiction_profiles p WHERE "+" AND ".join(clauses)+" ORDER BY p.country_code,p.jurisdiction_code",params).fetchall()
        return [self._decode(x) for x in rows]

    def registry_status(self):
        items=self.list_profiles(include_retired=True)
        return {"profile_count":len(items),"country_count":len({x["country_code"] for x in items}),
                "global_coverage_complete":False,"legal_compliance_certified":False}
