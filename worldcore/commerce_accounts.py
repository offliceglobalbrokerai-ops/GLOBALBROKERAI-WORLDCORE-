"""Provider-neutral customer billing profiles, separate from login identities.

This store records a commercial relationship against an existing person or
organization principal. It deliberately does not authenticate principals,
authorize access, collect payment credentials, or store tax identifiers.
"""
from __future__ import annotations

import re
import sqlite3
from pathlib import Path
from threading import RLock
from typing import Any
from uuid import uuid4

_PRINCIPAL_TYPES = frozenset({"person", "business"})
_COUNTRY = re.compile(r"^[A-Z]{2}$")
_LOCALE = re.compile(r"^[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})*$")
_CURRENCY = re.compile(r"^[A-Z]{3}$")


class CommerceAccountStore:
    """SQLite repository for one billing profile per person or organization."""

    def __init__(self, database_path: str | Path = "data/worldcore.db") -> None:
        self.database_path = str(database_path)
        self._lock = RLock()
        self._memory_uri = (
            "file:worldcore_commerce_" + uuid4().hex + "?mode=memory&cache=shared"
            if self.database_path == ":memory:" else None
        )
        self._anchor_connection = (
            sqlite3.connect(self._memory_uri, timeout=10, uri=True)
            if self._memory_uri else None
        )
        self._closed = False
        if self.database_path != ":memory:":
            Path(self.database_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        if self._closed:
            raise RuntimeError("CommerceAccountStore is closed")
        target = self._memory_uri or self.database_path
        connection = sqlite3.connect(target, timeout=10, uri=self._memory_uri is not None)
        connection.row_factory = sqlite3.Row
        return connection

    def close(self) -> None:
        """Release the in-memory database after all users of this store are finished."""
        with self._lock:
            if self._closed:
                return
            if self._anchor_connection is not None:
                self._anchor_connection.close()
                self._anchor_connection = None
            self._closed = True

    def _initialize(self) -> None:
        with self._lock, self._connect() as connection:
            connection.executescript("""
                CREATE TABLE IF NOT EXISTS commerce_accounts (
                    customer_id TEXT PRIMARY KEY,
                    principal_type TEXT NOT NULL CHECK(principal_type IN ('person', 'business')),
                    principal_id TEXT NOT NULL,
                    country_code TEXT,
                    preferred_locale TEXT,
                    currency_code TEXT,
                    billing_email TEXT,
                    billing_name TEXT,
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
                    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
                    UNIQUE(principal_type, principal_id)
                );
                CREATE INDEX IF NOT EXISTS idx_commerce_accounts_country
                    ON commerce_accounts(country_code);
            """)

    @staticmethod
    def _validate(principal_type: str, principal_id: str, country_code: str | None,
                  preferred_locale: str | None, currency_code: str | None,
                  billing_email: str | None, billing_name: str | None) -> tuple[str, ...]:
        if principal_type not in _PRINCIPAL_TYPES:
            raise ValueError("principal_type must be 'person' or 'business'")
        principal_id = principal_id.strip()
        if not principal_id or len(principal_id) > 200:
            raise ValueError("principal_id must contain 1 to 200 characters")
        country = country_code.strip().upper() if country_code else None
        locale = preferred_locale.strip() if preferred_locale else None
        currency = currency_code.strip().upper() if currency_code else None
        email = billing_email.strip() if billing_email else None
        name = billing_name.strip() if billing_name else None
        if country is not None and not _COUNTRY.fullmatch(country):
            raise ValueError("country_code must be a two-letter ISO-style code")
        if locale is not None and not _LOCALE.fullmatch(locale):
            raise ValueError("preferred_locale must be a language tag")
        if currency is not None and not _CURRENCY.fullmatch(currency):
            raise ValueError("currency_code must be a three-letter code")
        if email is not None and (len(email) > 254 or email.count("@") != 1 or " " in email):
            raise ValueError("billing_email must be a valid email address")
        if name is not None and len(name) > 200:
            raise ValueError("billing_name must be at most 200 characters")
        return principal_id, country, locale, currency, email, name

    def create_account(self, *, principal_type: str, principal_id: str,
                       country_code: str | None = None, preferred_locale: str | None = None,
                       currency_code: str | None = None, billing_email: str | None = None,
                       billing_name: str | None = None) -> dict[str, Any]:
        principal_id, country, locale, currency, email, name = self._validate(
            principal_type, principal_id, country_code, preferred_locale,
            currency_code, billing_email, billing_name
        )
        customer_id = str(uuid4())
        with self._lock, self._connect() as connection:
            try:
                connection.execute(
                    """INSERT INTO commerce_accounts
                       (customer_id, principal_type, principal_id, country_code,
                        preferred_locale, currency_code, billing_email, billing_name)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                    (customer_id, principal_type, principal_id, country, locale,
                     currency, email, name),
                )
            except sqlite3.IntegrityError as exc:
                raise ValueError("A commerce account already exists for this principal") from exc
            row = connection.execute(
                "SELECT * FROM commerce_accounts WHERE customer_id = ?", (customer_id,)
            ).fetchone()
        return dict(row)

    def get_by_principal(self, principal_type: str, principal_id: str) -> dict[str, Any] | None:
        if principal_type not in _PRINCIPAL_TYPES:
            raise ValueError("Unknown principal_type")
        clean_id = principal_id.strip()
        with self._lock, self._connect() as connection:
            row = connection.execute(
                """SELECT * FROM commerce_accounts
                   WHERE principal_type = ? AND principal_id = ?""",
                (principal_type, clean_id),
            ).fetchone()
        return dict(row) if row else None

    def update_preferences(self, customer_id: str, *, country_code: str | None = None,
                           preferred_locale: str | None = None,
                           currency_code: str | None = None,
                           billing_email: str | None = None,
                           billing_name: str | None = None) -> dict[str, Any] | None:
        with self._lock, self._connect() as connection:
            current = connection.execute(
                "SELECT * FROM commerce_accounts WHERE customer_id = ?", (customer_id,)
            ).fetchone()
            if current is None:
                return None
            values = self._validate(
                current["principal_type"], current["principal_id"],
                country_code if country_code is not None else current["country_code"],
                preferred_locale if preferred_locale is not None else current["preferred_locale"],
                currency_code if currency_code is not None else current["currency_code"],
                billing_email if billing_email is not None else current["billing_email"],
                billing_name if billing_name is not None else current["billing_name"],
            )
            _, country, locale, currency, email, name = values
            connection.execute(
                """UPDATE commerce_accounts SET country_code=?, preferred_locale=?,
                   currency_code=?, billing_email=?, billing_name=?,
                   updated_at=strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
                   WHERE customer_id=?""",
                (country, locale, currency, email, name, customer_id),
            )
            row = connection.execute(
                "SELECT * FROM commerce_accounts WHERE customer_id = ?", (customer_id,)
            ).fetchone()
        return dict(row)
