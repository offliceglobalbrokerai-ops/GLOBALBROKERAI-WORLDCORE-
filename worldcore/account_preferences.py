"""Per-account locale and market display preferences.

These preferences do not activate a market, enable payments, or establish legal/tax
availability. Country catalogue entries remain unverified until separately reviewed.
"""
from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from worldcore.jurisdiction_catalog import DEFAULT_CATALOG
from worldcore.schema_migrations import run_migrations

_LANGUAGE = re.compile(r"^[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})*$")
_CURRENCY = re.compile(r"^[A-Z]{3}$")
_COUNTRY = re.compile(r"^[A-Z]{2}$")
_CUSTOMER_TYPES = frozenset({
    "consumer", "entrepreneur", "family", "student", "company", "provider", "creator",
})


class AccountPreferences:
    """Persist user-controlled language, country, currency, timezone and entry type."""

    def __init__(self, database_path: str | Path = "data/worldcore.db") -> None:
        self.database_path = str(database_path)
        self._countries = self._load_countries()
        run_migrations(self.database_path)
        if self.database_path != ":memory:":
            Path(self.database_path).expanduser().parent.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _load_countries() -> dict[str, str]:
        payload = json.loads(DEFAULT_CATALOG.read_text(encoding="utf-8"))
        if payload.get("standard") != "ISO 3166-1 alpha-2":
            raise RuntimeError("Bundled country catalogue has an unsupported standard")
        entries = payload.get("entries")
        if not isinstance(entries, list) or len(entries) != payload.get("entry_count"):
            raise RuntimeError("Bundled country catalogue failed its entry-count check")
        result: dict[str, str] = {}
        for item in entries:
            if (
                not isinstance(item, dict)
                or set(item) != {"code", "name"}
                or not isinstance(item["code"], str)
                or not isinstance(item["name"], str)
            ):
                raise RuntimeError("Bundled country catalogue contains an invalid entry")
            code = item["code"].upper()
            if not _COUNTRY.fullmatch(code) or code in result:
                raise RuntimeError("Bundled country catalogue contains a duplicate or invalid code")
            result[code] = item["name"]
        return result

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA busy_timeout=10000")
        return connection

    @staticmethod
    def _validate(updates: dict[str, Any]) -> dict[str, Any]:
        allowed = {
            "language", "country_code", "currency_code", "time_zone", "customer_type"
        }
        unknown = set(updates) - allowed
        if unknown:
            raise ValueError(f"Unsupported preference fields: {', '.join(sorted(unknown))}")
        clean = dict(updates)
        if "language" in clean:
            value = clean["language"]
            if not isinstance(value, str) or not _LANGUAGE.fullmatch(value):
                raise ValueError("language must be a valid BCP 47 language tag")
        if "country_code" in clean and clean["country_code"] is not None:
            value = clean["country_code"]
            if not isinstance(value, str) or not _COUNTRY.fullmatch(value.upper()):
                raise ValueError("country_code must be a two-letter ISO code")
            clean["country_code"] = value.upper()
        if "currency_code" in clean and clean["currency_code"] is not None:
            value = clean["currency_code"]
            if not isinstance(value, str) or not _CURRENCY.fullmatch(value.upper()):
                raise ValueError("currency_code must be a three-letter code")
            clean["currency_code"] = value.upper()
        if "time_zone" in clean:
            value = clean["time_zone"]
            if not isinstance(value, str) or not value.strip() or len(value) > 80:
                raise ValueError("time_zone must be a valid IANA timezone")
            try:
                ZoneInfo(value)
            except (ZoneInfoNotFoundError, ValueError) as exc:
                raise ValueError("time_zone must be a valid IANA timezone") from exc
        if "customer_type" in clean:
            value = clean["customer_type"]
            if not isinstance(value, str) or value not in _CUSTOMER_TYPES:
                raise ValueError("unsupported customer_type")
        return clean

    def get(self, user_id: str) -> dict[str, Any]:
        with self._connect() as db:
            row = db.execute(
                "SELECT language,country_code,currency_code,time_zone,customer_type,updated_at "
                "FROM account_preferences WHERE user_id=?",
                (user_id,),
            ).fetchone()
        if row is None:
            return {
                "user_id": user_id,
                "language": "en",
                "country_code": None,
                "country_name": None,
                "currency_code": None,
                "time_zone": "UTC",
                "customer_type": "consumer",
                "customized": False,
            }
        result = dict(row)
        result["user_id"] = user_id
        result["country_name"] = self._countries.get(result["country_code"])
        result["customized"] = True
        return result

    def validate_updates(self, updates: dict[str, Any]) -> dict[str, Any]:
        clean = self._validate(updates)
        country_code = clean.get("country_code")
        if country_code is not None and country_code not in self._countries:
            raise ValueError(
                "country_code is not present in the bundled ISO reference catalogue"
            )
        return clean

    def update(self, user_id: str, updates: dict[str, Any]) -> dict[str, Any]:
        clean = self.validate_updates(updates)
        if not clean:
            return self.get(user_id)
        defaults = {
            "language": "en",
            "country_code": None,
            "currency_code": None,
            "time_zone": "UTC",
            "customer_type": "consumer",
        }
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT language,country_code,currency_code,time_zone,customer_type "
                "FROM account_preferences WHERE user_id=?",
                (user_id,),
            ).fetchone()
            values = dict(row) if row is not None else defaults.copy()
            values.update(clean)
            db.execute("""
                INSERT INTO account_preferences(
                    user_id,language,country_code,currency_code,time_zone,customer_type
                ) VALUES(?,?,?,?,?,?)
                ON CONFLICT(user_id) DO UPDATE SET
                    language=excluded.language,
                    country_code=excluded.country_code,
                    currency_code=excluded.currency_code,
                    time_zone=excluded.time_zone,
                    customer_type=excluded.customer_type,
                    updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')
            """, (
                user_id, values["language"], values["country_code"],
                values["currency_code"], values["time_zone"], values["customer_type"],
            ))
        return self.get(user_id)

    def options(self) -> dict[str, Any]:
        return {
            "countries": [
                {"country_code": code, "country_name": name, "market_status": "unverified"}
                for code, name in sorted(self._countries.items())
            ],
            "customer_types": sorted(_CUSTOMER_TYPES),
            "language_preference_note": (
                "Language selection stores a BCP 47 preference; translation coverage is not guaranteed."
            ),
            "currency_preference_note": (
                "Display preference only; it does not enable payments or confirm market support."
            ),
            "market_note": (
                "Country entries are reference data, not proof of legal, tax, sales or payment availability."
            ),
        }
