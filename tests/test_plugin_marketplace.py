from __future__ import annotations

import pytest

from worldcore.plugins.marketplace import MarketplaceError, PluginMarketplace


@pytest.fixture
def marketplace(tmp_path):
    return PluginMarketplace(tmp_path / "marketplace.sqlite3", platform_fee_bps=2_000)


def manifest(plugin_id: str = "sample.tool", version: str = "1.0.0"):
    return {
        "plugin_id": plugin_id,
        "version": version,
        "description": "A test plugin",
        "permissions": ["documents.read"],
        "dependencies": {},
        "entrypoint": "plugin.py",
    }


def submit(marketplace, **overrides):
    values = {
        "publisher_id": "publisher-1",
        "title": "Sample Tool",
        "summary": "A plugin used by marketplace tests.",
        "category": "productivity",
        "manifest": manifest(),
        "price_minor": 500,
        "currency": "EUR",
        "billing_period": "month",
    }
    values.update(overrides)
    return marketplace.submit_listing(**values)


def test_listing_requires_review_before_it_is_browsable(marketplace):
    listing = submit(marketplace)
    assert listing["status"] == "pending_review"
    assert marketplace.browse() == []

    approved = marketplace.review(
        listing["listing_id"], approved=True, reviewer_id="reviewer-1"
    )
    assert approved["status"] == "approved"
    assert marketplace.browse() == []

    published = marketplace.publish(listing["listing_id"])
    assert published["status"] == "published"
    assert len(marketplace.browse(category="productivity")) == 1


def test_rejected_listing_cannot_be_published(marketplace):
    listing = submit(marketplace)
    marketplace.review(
        listing["listing_id"], approved=False,
        reviewer_id="reviewer-1", note="Needs more information",
    )
    with pytest.raises(MarketplaceError):
        marketplace.publish(listing["listing_id"])


def test_duplicate_plugin_version_is_rejected(marketplace):
    submit(marketplace)
    with pytest.raises(MarketplaceError):
        submit(marketplace)


def test_invalid_manifest_is_rejected(marketplace):
    with pytest.raises((MarketplaceError, ValueError, TypeError)):
        submit(marketplace, manifest={"plugin_id": "../bad", "version": "1.0.0"})


def test_publisher_can_withdraw_only_own_listing(marketplace):
    listing = submit(marketplace)
    with pytest.raises(MarketplaceError):
        marketplace.withdraw(listing["listing_id"], publisher_id="someone-else")
    withdrawn = marketplace.withdraw(listing["listing_id"], publisher_id="publisher-1")
    assert withdrawn["status"] == "withdrawn"


def test_suspended_listing_disappears_from_browse(marketplace):
    listing = submit(marketplace)
    marketplace.review(listing["listing_id"], approved=True, reviewer_id="reviewer-1")
    marketplace.publish(listing["listing_id"])
    marketplace.suspend(listing["listing_id"], reason="Security review")
    assert marketplace.browse() == []


def test_settled_sale_records_idempotent_revenue_split(marketplace):
    listing = submit(marketplace)
    marketplace.review(listing["listing_id"], approved=True, reviewer_id="reviewer-1")
    marketplace.publish(listing["listing_id"])

    sale = marketplace.record_settled_sale(
        provider_transaction_id="provider-tx-001",
        plugin_id="sample.tool",
        version="1.0.0",
        gross_minor=1_000,
        currency="EUR",
    )
    assert sale["gross_minor"] == 1_000
    assert sale["platform_fee_minor"] == 200
    assert sale["publisher_net_minor"] == 800

    summary = marketplace.revenue_summary(publisher_id="publisher-1")
    assert summary["totals"] == [{
        "currency": "EUR",
        "gross_minor": 1_000,
        "platform_fee_minor": 200,
        "publisher_net_minor": 800,
        "sale_count": 1,
    }]

    with pytest.raises(MarketplaceError):
        marketplace.record_settled_sale(
            provider_transaction_id="provider-tx-001",
            plugin_id="sample.tool",
            version="1.0.0",
            gross_minor=1_000,
            currency="EUR",
        )


def test_sales_require_a_published_listing(marketplace):
    submit(marketplace)
    with pytest.raises(MarketplaceError):
        marketplace.record_settled_sale(
            provider_transaction_id="provider-tx-002",
            plugin_id="sample.tool",
            version="1.0.0",
            gross_minor=500,
            currency="EUR",
        )


def test_free_listing_must_have_zero_price(marketplace):
    with pytest.raises(MarketplaceError):
        submit(marketplace, price_minor=100, billing_period="free")


def test_platform_fee_validation():
    with pytest.raises(ValueError):
        PluginMarketplace(":memory:", platform_fee_bps=10_001)
