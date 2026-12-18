from worldcore.jurisdictions import JurisdictionRegistry
from worldcore.jurisdiction_catalog import load_country_catalog

def test_bundled_catalogue_has_249_unique_alpha2_entries():
    result=load_country_catalog(JurisdictionRegistry(":memory:"))
    assert result["catalogue_entries"]==249
    assert result["inserted"]==249
    assert result["all_profiles_unverified"] is True

def test_catalogue_load_is_idempotent():
    registry=JurisdictionRegistry(":memory:")
    first=load_country_catalog(registry)
    second=load_country_catalog(registry)
    assert first["inserted"]==249
    assert second["inserted"]==0 and second["skipped_existing"]==249

def test_seeded_country_profiles_do_not_assume_commercial_capabilities():
    registry=JurisdictionRegistry(":memory:")
    load_country_catalog(registry)
    profile=registry.get("CZ")
    assert profile["display_name"]=="Czechia"
    assert profile["status"]=="unverified"
    assert profile["sales_status"]=="unknown"
    assert profile["payment_status"]=="unknown"
    assert profile["tax_status"]=="not_configured"
