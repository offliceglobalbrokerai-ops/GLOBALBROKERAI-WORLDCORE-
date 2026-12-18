"""WORLDCORE plugin marketplace catalogue and revenue ledger.

This module stores listings, review decisions, publication state, and a
transparent revenue split ledger. It does NOT execute plugin code, grant
runtime permissions, process payments, or transfer payouts. The API layer
must authenticate publishers/reviewers and verify payment-provider events.
"""
from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path
from typing import Any

from worldcore.plugins.package_manifest import PackageManifest

_IDENTIFIER = re.compile(r"^[a-z][a-z0-9]*(?:[._-][a-z0-9]+)*$")
_CURRENCIES = frozenset({
    "AUD", "BRL", "CAD", "CHF", "CNY", "CZK", "DKK", "EUR", "GBP",
    "HKD", "INR", "JPY", "KRW", "MXN", "NOK", "NZD", "PLN", "SEK",
    "SGD", "USD", "ZAR",
})
_BILLING_PERIODS = frozenset({"free", "one_time", "month", "year"})


class MarketplaceError(ValueError):
    """Raised when a marketplace operation violates validation or state rules."""


class PluginMarketplace:
    """SQLite-backed plugin catalogue with moderation-first publication.

    The caller must enforce authentication and roles before invoking write
    methods. A successful review is not a security certification: package
    scanning, sandbox execution, and runtime policy enforcement are separate
    responsibilities of the platform.
    """

    def __init__(
        self,
        database_path: str | Path,
        *,
        platform_fee_bps: int = 2_000,
    ) -> None:
        if isinstance(platform_fee_bps, bool) or not isinstance(platform_fee_bps, int):
            raise TypeError("platform_fee_bps must be an integer")
        if not 0 <= platform_fee_bps <= 10_000:
            raise ValueError("platform_fee_bps must be between 0 and 10000")
        self.database_path = str(database_path)
        self.platform_fee_bps = platform_fee_bps
        Path(self.database_path).parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.database_path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        db.execute("PRAGMA busy_timeout = 10000")
        return db

    def _initialize(self) -> None:
        with self._connect() as db:
            db.execute(
                """
                CREATE TABLE IF NOT EXISTS plugin_marketplace_listings (
                    listing_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    plugin_id TEXT NOT NULL,
                    version TEXT NOT NULL,
                    publisher_id TEXT NOT NULL,
                    title TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    category TEXT NOT NULL,
                    manifest_json TEXT NOT NULL,
                    price_minor INTEGER NOT NULL CHECK(price_minor >= 0),
                    currency TEXT NOT NULL,
                    billing_period TEXT NOT NULL,
                    status TEXT NOT NULL CHECK(status IN (
                        'pending_review', 'approved', 'published',
                        'rejected', 'suspended', 'withdrawn'
                    )),
                    review_note TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(plugin_id, version)
                )
                """
            )
            db.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_plugin_marketplace_browse
                ON plugin_marketplace_listings(status, category, title)
                """
            )
            db.execute(
                """
                CREATE TABLE IF NOT EXISTS plugin_marketplace_sales (
                    sale_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    provider_transaction_id TEXT NOT NULL UNIQUE,
                    plugin_id TEXT NOT NULL,
                    version TEXT NOT NULL,
                    publisher_id TEXT NOT NULL,
                    gross_minor INTEGER NOT NULL CHECK(gross_minor > 0),
                    platform_fee_minor INTEGER NOT NULL CHECK(platform_fee_minor >= 0),
                    publisher_net_minor INTEGER NOT NULL CHECK(publisher_net_minor >= 0),
                    currency TEXT NOT NULL,
                    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )

    @staticmethod
    def _identifier(value: str, field: str) -> str:
        if not isinstance(value, str) or not _IDENTIFIER.fullmatch(value):
            raise MarketplaceError(f"{field} must be a lowercase identifier")
        return value

    @staticmethod
    def _required_text(value: str, field: str, limit: int) -> str:
        if not isinstance(value, str):
            raise MarketplaceError(f"{field} must be a string")
        value = value.strip()
        if not value or len(value) > limit:
            raise MarketplaceError(f"{field} must contain 1 to {limit} characters")
        return value

    @staticmethod
    def _row(row: sqlite3.Row | None) -> dict[str, Any] | None:
        if row is None:
            return None
        result = dict(row)
        result["manifest"] = json.loads(result.pop("manifest_json"))
        return result

    def submit_listing(
        self,
        *,
        publisher_id: str,
        title: str,
        summary: str,
        category: str,
        manifest: dict[str, Any],
        price_minor: int = 0,
        currency: str = "EUR",
        billing_period: str = "free",
    ) -> dict[str, Any]:
        """Submit a new immutable plugin version for moderation."""
        publisher_id = self._required_text(publisher_id, "publisher_id", 160)
        title = self._required_text(title, "title", 120)
        summary = self._required_text(summary, "summary", 1000)
        category = self._identifier(category, "category")
        parsed = PackageManifest.from_dict(manifest)
        if isinstance(price_minor, bool) or not isinstance(price_minor, int):
            raise MarketplaceError("price_minor must be an integer in minor currency units")
        if price_minor < 0 or price_minor > 9_000_000_000_000_000:
            raise MarketplaceError("price_minor is outside the supported range")
        if currency not in _CURRENCIES:
            raise MarketplaceError("unsupported currency code")
        if billing_period not in _BILLING_PERIODS:
            raise MarketplaceError("unsupported billing_period")
        if (billing_period == "free") != (price_minor == 0):
            raise MarketplaceError("free listings must cost zero; paid listings need a billing period")
        if billing_period != "free" and price_minor == 0:
            raise MarketplaceError("paid listings must have a positive price")
        data = parsed.to_dict()
        try:
            with self._connect() as db:
                cursor = db.execute(
                    """
                    INSERT INTO plugin_marketplace_listings (
                        plugin_id, version, publisher_id, title, summary, category,
                        manifest_json, price_minor, currency, billing_period, status
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending_review')
                    """,
                    (
                        parsed.plugin_id, parsed.version, publisher_id, title, summary,
                        category, json.dumps(data, sort_keys=True, separators=(",", ":")),
                        price_minor, currency, billing_period,
                    ),
                )
                row = db.execute(
                    "SELECT * FROM plugin_marketplace_listings WHERE listing_id = ?",
                    (cursor.lastrowid,),
                ).fetchone()
        except sqlite3.IntegrityError as exc:
            raise MarketplaceError("this plugin version has already been submitted") from exc
        return self._row(row)  # type: ignore[return-value]

    def review(
        self,
        listing_id: int,
        *,
        approved: bool,
        reviewer_id: str,
        note: str = "",
    ) -> dict[str, Any]:
        """Approve or reject a pending listing. Publication remains a separate step."""
        if not isinstance(approved, bool):
            raise MarketplaceError("approved must be a boolean")
        self._required_text(reviewer_id, "reviewer_id", 160)
        if not isinstance(note, str) or len(note) > 2000:
            raise MarketplaceError("note must be a string of at most 2000 characters")
        target = "approved" if approved else "rejected"
        with self._connect() as db:
            cursor = db.execute(
                """
                UPDATE plugin_marketplace_listings
                SET status = ?, review_note = ?, updated_at = CURRENT_TIMESTAMP
                WHERE listing_id = ? AND status = 'pending_review'
                """,
                (target, note.strip(), listing_id),
            )
            if cursor.rowcount != 1:
                raise MarketplaceError("listing does not exist or is not awaiting review")
            row = db.execute(
                "SELECT * FROM plugin_marketplace_listings WHERE listing_id = ?",
                (listing_id,),
            ).fetchone()
        return self._row(row)  # type: ignore[return-value]

    def publish(self, listing_id: int) -> dict[str, Any]:
        """Publish only a listing that has passed the explicit review step."""
        with self._connect() as db:
            cursor = db.execute(
                """
                UPDATE plugin_marketplace_listings
                SET status = 'published', updated_at = CURRENT_TIMESTAMP
                WHERE listing_id = ? AND status = 'approved'
                """,
                (listing_id,),
            )
            if cursor.rowcount != 1:
                raise MarketplaceError("only an approved listing can be published")
            row = db.execute(
                "SELECT * FROM plugin_marketplace_listings WHERE listing_id = ?",
                (listing_id,),
            ).fetchone()
        return self._row(row)  # type: ignore[return-value]

    def suspend(self, listing_id: int, *, reason: str) -> dict[str, Any]:
        """Remove a published listing from discovery pending further investigation."""
        reason = self._required_text(reason, "reason", 2000)
        with self._connect() as db:
            cursor = db.execute(
                """
                UPDATE plugin_marketplace_listings
                SET status = 'suspended', review_note = ?, updated_at = CURRENT_TIMESTAMP
                WHERE listing_id = ? AND status = 'published'
                """,
                (reason, listing_id),
            )
            if cursor.rowcount != 1:
                raise MarketplaceError("only a published listing can be suspended")
            row = db.execute(
                "SELECT * FROM plugin_marketplace_listings WHERE listing_id = ?",
                (listing_id,),
            ).fetchone()
        return self._row(row)  # type: ignore[return-value]

    def withdraw(self, listing_id: int, *, publisher_id: str) -> dict[str, Any]:
        """Allow the owning publisher to withdraw a listing."""
        publisher_id = self._required_text(publisher_id, "publisher_id", 160)
        with self._connect() as db:
            cursor = db.execute(
                """
                UPDATE plugin_marketplace_listings
                SET status = 'withdrawn', updated_at = CURRENT_TIMESTAMP
                WHERE listing_id = ? AND publisher_id = ?
                  AND status IN ('pending_review', 'approved', 'published', 'suspended')
                """,
                (listing_id, publisher_id),
            )
            if cursor.rowcount != 1:
                raise MarketplaceError("listing not found, not owned by publisher, or already closed")
            row = db.execute(
                "SELECT * FROM plugin_marketplace_listings WHERE listing_id = ?",
                (listing_id,),
            ).fetchone()
        return self._row(row)  # type: ignore[return-value]

    def get_listing(self, listing_id: int) -> dict[str, Any] | None:
        with self._connect() as db:
            row = db.execute(
                "SELECT * FROM plugin_marketplace_listings WHERE listing_id = ?",
                (listing_id,),
            ).fetchone()
        return self._row(row)

    def browse(
        self,
        *,
        category: str | None = None,
        query: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        """Browse published listings only; query matching is intentionally simple."""
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
            raise MarketplaceError("limit must be an integer from 1 to 100")
        if isinstance(offset, bool) or not isinstance(offset, int) or offset < 0:
            raise MarketplaceError("offset must be a non-negative integer")
        clauses = ["status = 'published'"]
        params: list[Any] = []
        if category is not None:
            clauses.append("category = ?")
            params.append(self._identifier(category, "category"))
        if query is not None:
            if not isinstance(query, str) or len(query) > 120:
                raise MarketplaceError("query must be a string of at most 120 characters")
            query = query.strip()
            if query:
                clauses.append("(title LIKE ? OR summary LIKE ? OR plugin_id LIKE ?)")
                pattern = f"%{query}%"
                params.extend([pattern, pattern, pattern])
        params.extend([limit, offset])
        with self._connect() as db:
            rows = db.execute(
                f"""
                SELECT * FROM plugin_marketplace_listings
                WHERE {' AND '.join(clauses)}
                ORDER BY title COLLATE NOCASE, plugin_id, version DESC
                LIMIT ? OFFSET ?
                """,
                params,
            ).fetchall()
        return [self._row(row) for row in rows]  # type: ignore[misc]

    def record_settled_sale(
        self,
        *,
        provider_transaction_id: str,
        plugin_id: str,
        version: str,
        gross_minor: int,
        currency: str,
    ) -> dict[str, Any]:
        """Record a sale only after the caller verifies provider settlement.

        This method does not call a payment provider or transfer money. The
        provider transaction ID is idempotent and can be recorded only once.
        """
        provider_transaction_id = self._required_text(
            provider_transaction_id, "provider_transaction_id", 200
        )
        self._identifier(plugin_id, "plugin_id")
        self._required_text(version, "version", 100)
        if isinstance(gross_minor, bool) or not isinstance(gross_minor, int) or gross_minor <= 0:
            raise MarketplaceError("gross_minor must be a positive integer")
        if currency not in _CURRENCIES:
            raise MarketplaceError("unsupported currency code")
        with self._connect() as db:
            listing = db.execute(
                """
                SELECT publisher_id, currency FROM plugin_marketplace_listings
                WHERE plugin_id = ? AND version = ? AND status = 'published'
                """,
                (plugin_id, version),
            ).fetchone()
            if listing is None:
                raise MarketplaceError("sale requires a currently published plugin version")
            if listing["currency"] != currency:
                raise MarketplaceError("sale currency does not match listing currency")
            fee = (gross_minor * self.platform_fee_bps + 5_000) // 10_000
            net = gross_minor - fee
            try:
                cursor = db.execute(
                    """
                    INSERT INTO plugin_marketplace_sales (
                        provider_transaction_id, plugin_id, version, publisher_id,
                        gross_minor, platform_fee_minor, publisher_net_minor, currency
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        provider_transaction_id, plugin_id, version, listing["publisher_id"],
                        gross_minor, fee, net, currency,
                    ),
                )
            except sqlite3.IntegrityError as exc:
                raise MarketplaceError("provider transaction has already been recorded") from exc
            row = db.execute(
                "SELECT * FROM plugin_marketplace_sales WHERE sale_id = ?",
                (cursor.lastrowid,),
            ).fetchone()
        return dict(row)

    def revenue_summary(self, *, publisher_id: str | None = None) -> dict[str, Any]:
        """Return recorded gross, platform fee, and publisher net totals by currency."""
        sql = """
            SELECT currency, SUM(gross_minor) AS gross_minor,
                   SUM(platform_fee_minor) AS platform_fee_minor,
                   SUM(publisher_net_minor) AS publisher_net_minor,
                   COUNT(*) AS sale_count
            FROM plugin_marketplace_sales
        """
        params: tuple[Any, ...] = ()
        if publisher_id is not None:
            publisher_id = self._required_text(publisher_id, "publisher_id", 160)
            sql += " WHERE publisher_id = ?"
            params = (publisher_id,)
        sql += " GROUP BY currency ORDER BY currency"
        with self._connect() as db:
            rows = db.execute(sql, params).fetchall()
        return {
            "platform_fee_bps": self.platform_fee_bps,
            "settlement_note": "Recorded provider-settled sales only; no payouts are initiated.",
            "totals": [dict(row) for row in rows],
        }
