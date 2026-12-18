from worldcore.currency_registry import CurrencyRegistry


def test_currency_metadata_requires_independent_review(tmp_path):
    registry = CurrencyRegistry(tmp_path / "currencies.db")
    draft = registry.create_draft(
        currency_code="eur", display_name="Euro", minor_unit=2,
        numeric_code="978", created_by="creator",
    )
    assert draft["status"] == "draft"
    assert registry.get_active("EUR") is None
    try:
        registry.approve(
            "EUR", draft["version"], approver_id="creator",
            source_reference="iso-4217-review", reviewed_at="2026-01-01T00:00:00Z",
        )
    except ValueError as exc:
        assert "cannot approve" in str(exc)
    else:
        raise AssertionError("Currency creator approved their own metadata")
    active = registry.approve(
        "EUR", draft["version"], approver_id="reviewer",
        source_reference="iso-4217-review", reviewed_at="2026-01-01T00:00:00Z",
    )
    assert active["status"] == "active"
    assert registry.get_active("EUR")["minor_unit"] == 2


def test_currency_minor_units_are_not_assumed_and_are_validated(tmp_path):
    registry = CurrencyRegistry(tmp_path / "currencies.db")
    zero_decimal = registry.create_draft(
        currency_code="JPY", display_name="Japanese yen", minor_unit=0,
        created_by="creator",
    )
    three_decimal = registry.create_draft(
        currency_code="KWD", display_name="Kuwaiti dinar", minor_unit=3,
        created_by="creator",
    )
    assert zero_decimal["minor_unit"] == 0
    assert three_decimal["minor_unit"] == 3
    for value in (-1, 5, True):
        try:
            registry.create_draft(
                currency_code="XXX", display_name="Test currency",
                minor_unit=value, created_by="creator",
            )
        except ValueError:
            pass
        else:
            raise AssertionError(f"Invalid minor unit accepted: {value!r}")


def test_currency_versions_and_audit_history(tmp_path):
    registry = CurrencyRegistry(tmp_path / "currencies.db")
    first = registry.create_draft(
        currency_code="EUR", display_name="Euro", minor_unit=2, created_by="admin-1",
    )
    registry.approve(
        "EUR", first["version"], approver_id="reviewer-1",
        source_reference="official-reference", reviewed_at="2026-01-01T00:00:00Z",
    )
    second = registry.create_draft(
        currency_code="EUR", display_name="Euro updated", minor_unit=2, created_by="admin-2",
    )
    assert second["version"] == 2
    assert registry.get_active("EUR")["version"] == 1
    registry.approve(
        "EUR", second["version"], approver_id="reviewer-2",
        source_reference="official-reference-v2", reviewed_at="2026-06-01T00:00:00Z",
    )
    assert registry.get_active("EUR")["version"] == 2
    actions = {event["action"] for event in registry.audit_history("EUR")}
    assert actions == {"draft_created", "metadata_approved", "metadata_replaced"}
    assert len(registry.audit_history("EUR")) == 5


def test_currency_registry_in_memory_persists():
    registry = CurrencyRegistry(":memory:")
    draft = registry.create_draft(
        currency_code="EUR", display_name="Euro", minor_unit=2, created_by="creator",
    )
    assert registry.list_admin()[0]["version"] == draft["version"]
