from worldcore.commerce_catalog import (
    free_core_invariants,
    get_offering,
    list_offerings,
    require_sellable,
)


def test_free_core_is_the_only_currently_sellable_offering():
    sellable = [
        item["offering_id"]
        for item in list_offerings()
        if item["availability"] == "available"
    ]
    assert sellable == ["worldcore.free"]
    assert require_sellable("worldcore.free").permanently_free is True


def test_planned_offerings_cannot_be_sold():
    for item in list_offerings():
        if item["availability"] == "planned":
            try:
                require_sellable(item["offering_id"])
            except ValueError as exc:
                assert "not approved for sale" in str(exc)
            else:
                raise AssertionError(f"{item['offering_id']} must not be sellable")


def test_unknown_offering_is_rejected():
    try:
        require_sellable("does.not.exist")
    except KeyError:
        pass
    else:
        raise AssertionError("Unknown offering must be rejected")


def test_free_core_invariants_are_explicit_and_permanent():
    invariants = free_core_invariants()
    assert invariants["exists"] is True
    assert invariants["permanently_free"] is True
    assert invariants["billing_model_is_free"] is True
    assert invariants["remote_license_required"] is False
    assert invariants["payment_required"] is False
    assert invariants["premium_cancellation_can_disable_free_core"] is False
    assert get_offering("worldcore.free") is not None


def test_catalogue_contains_global_customer_segments():
    audience = {
        segment
        for item in list_offerings()
        for segment in item["audience"]
    }
    assert {"individuals", "businesses", "software_platforms", "enterprises"} <= audience


def test_catalogue_covers_all_public_product_areas_without_marking_them_sellable():
    expected = {
        "workspace.personal",
        "pico.intelligence",
        "ai.orchestration",
        "workspace.business",
        "integration.api",
        "marketplace.plugins",
        "intelligence.global-trade",
        "enterprise.governance",
        "jurisdiction.compliance",
        "platform.white-label",
    }
    catalogue = {item["offering_id"]: item for item in list_offerings()}
    assert expected <= catalogue.keys()
    assert all(catalogue[item_id]["availability"] == "planned" for item_id in expected)
    assert catalogue["worldcore.free"]["availability"] == "available"
