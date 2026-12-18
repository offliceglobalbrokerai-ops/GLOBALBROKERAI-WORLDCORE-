from worldcore.commerce_pricing import CommercePricingStore, evaluate_commerce_region
from worldcore.jurisdiction_rules import JurisdictionRule, JurisdictionRuleRegistry


def make_rule(rule_type, decision="allow"):
    return JurisdictionRule(
        country_code="CZ", jurisdiction_code="COUNTRY", rule_type=rule_type,
        rule_id=f"commerce.{rule_type}", version=1, status="active",
        decision=decision, source_reference=f"https://example.test/{rule_type}",
        source_publisher="Independent review source", reviewed_at="2026-01-01T00:00:00Z",
        review_due_at="2027-01-01T00:00:00Z", reviewer="reviewer-1",
        owner="owner-1",
    )


def test_draft_price_is_versioned_and_never_public(tmp_path):
    store = CommercePricingStore(tmp_path / "pricing.db")
    draft = store.create_draft(
        offering_id="pico.intelligence", country_code="cz", currency_code="eur",
        amount_minor=1299, billing_interval="month", created_by="admin-1",
        effective_from="2026-01-01T00:00:00Z",
    )
    assert draft["status"] == "draft"
    assert draft["country_code"] == "CZ"
    assert draft["currency_code"] == "EUR"
    assert draft["amount_minor"] == 1299
    assert draft["version"] == 1
    subnational = store.create_draft(
        offering_id="pico.intelligence", country_code="CZ", jurisdiction_code="CZ-10",
        currency_code="EUR", amount_minor=1399, billing_interval="month",
        created_by="admin-1", effective_from="2026-01-01T00:00:00Z",
    )
    assert subnational["version"] == 1
    assert subnational["jurisdiction_code"] == "CZ-10"
    assert store.get_active(
        offering_id="pico.intelligence", country_code="CZ", currency_code="EUR"
    ) is None


def test_free_core_cannot_receive_price(tmp_path):
    store = CommercePricingStore(tmp_path / "pricing.db")
    try:
        store.create_draft(
            offering_id="worldcore.free", country_code="CZ", currency_code="CZK",
            amount_minor=1, billing_interval="one_time", created_by="admin-1",
            effective_from="2026-01-01T00:00:00Z",
        )
    except ValueError as exc:
        assert "Free Core" in str(exc)
    else:
        raise AssertionError("Free Core must never receive a price")


def test_unknown_offering_and_invalid_price_data_are_rejected(tmp_path):
    store = CommercePricingStore(tmp_path / "pricing.db")
    base = dict(country_code="CZ", currency_code="EUR", amount_minor=100,
                billing_interval="month", created_by="admin-1",
                effective_from="2026-01-01T00:00:00Z")
    try:
        store.create_draft(offering_id="unknown", **base)
    except KeyError:
        pass
    else:
        raise AssertionError("Unknown offering accepted")
    for changes in ({"amount_minor": 0}, {"currency_code": "EURO"},
                    {"billing_interval": "daily"},
                    {"jurisdiction_code": "US-CA"},
                    {"effective_until": "2025-01-01T00:00:00Z"}):
        values = {**base, **changes}
        try:
            store.create_draft(offering_id="pico.intelligence", **values)
        except ValueError:
            pass
        else:
            raise AssertionError(f"Invalid price accepted: {changes}")


def test_creator_cannot_approve_and_unreleased_offering_cannot_activate(tmp_path):
    store = CommercePricingStore(tmp_path / "pricing.db")
    draft = store.create_draft(
        offering_id="pico.intelligence", country_code="CZ", currency_code="EUR",
        amount_minor=1299, billing_interval="month", created_by="creator",
        effective_from="2026-01-01T00:00:00Z",
    )
    evidence = dict(sales_evidence_ref="sales-review-1", tax_evidence_ref="tax-review-1",
                    payment_evidence_ref="payment-review-1")
    try:
        store.approve(draft["price_id"], approver_id="creator", **evidence)
    except ValueError as exc:
        assert "cannot approve" in str(exc)
    else:
        raise AssertionError("Creator approved own price")
    approved = store.approve(draft["price_id"], approver_id="reviewer", **evidence)
    assert approved["status"] == "approved"
    try:
        store.activate(draft["price_id"], actor_id="admin")
    except ValueError as exc:
        assert "not approved for sale" in str(exc)
    else:
        raise AssertionError("Planned offering price activated")


def test_region_readiness_fails_closed_when_rules_are_missing(tmp_path):
    rules = JurisdictionRuleRegistry(tmp_path / "rules.db")
    result = evaluate_commerce_region(rules, country_code="CZ")
    assert result["decision"] == "manual_review_required"
    assert all(item["decision"] == "manual_review_required" for item in result["checks"].values())
    assert result["legal_compliance_certified"] is False


def test_region_readiness_requires_all_three_explicit_active_rules(tmp_path):
    rules = JurisdictionRuleRegistry(tmp_path / "rules.db")
    for kind in ("sales", "tax", "payments"):
        rules.register(make_rule(kind))
    result = evaluate_commerce_region(rules, country_code="CZ")
    assert result["decision"] == "allow"
    assert result["price_book_configured"] is None
    assert result["legal_compliance_certified"] is False


def test_region_denial_overrides_other_allow_decisions(tmp_path):
    rules = JurisdictionRuleRegistry(tmp_path / "rules.db")
    rules.register(make_rule("sales"))
    rules.register(make_rule("tax", "deny"))
    rules.register(make_rule("payments"))
    assert evaluate_commerce_region(rules, country_code="CZ")["decision"] == "deny"


def test_in_memory_price_store_persists_across_connections():
    store = CommercePricingStore(":memory:")
    draft = store.create_draft(
        offering_id="pico.intelligence", country_code="CZ", currency_code="EUR",
        amount_minor=1299, billing_interval="month", created_by="creator",
        effective_from="2026-01-01T00:00:00Z",
    )
    assert store.list_admin(status="draft")[0]["price_id"] == draft["price_id"]
