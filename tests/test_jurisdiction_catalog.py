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


def test_subdivision_catalog_import_requires_country_and_is_idempotent(tmp_path):
    import json
    from worldcore.jurisdiction_catalog import load_subdivision_catalog
    registry=JurisdictionRegistry(":memory:")
    load_country_catalog(registry)
    path=tmp_path/"subdivisions.json"
    path.write_text(json.dumps({"schema_version":1,"standard":"ISO 3166-2",
        "entry_count":1,"source_reference":"https://example.test/official",
        "entries":[{"code":"US-CA","name":"California"}]}),encoding="utf-8")
    first=load_subdivision_catalog(registry,path)
    second=load_subdivision_catalog(registry,path)
    assert first["inserted"]==1 and second["skipped_existing"]==1
    assert registry.get("US","US-CA")["display_name"]=="California"

def test_subdivision_catalog_rejects_missing_parent_country(tmp_path):
    import json
    from worldcore.jurisdiction_catalog import load_subdivision_catalog
    path=tmp_path/"subdivisions.json"
    path.write_text(json.dumps({"schema_version":1,"standard":"ISO 3166-2",
        "entry_count":1,"source_reference":"https://example.test/official",
        "entries":[{"code":"XX-AAA","name":"Example"}]}),encoding="utf-8")
    try:
        load_subdivision_catalog(JurisdictionRegistry(":memory:"),path)
    except ValueError as exc:
        assert "country profile must be loaded" in str(exc)
    else:
        raise AssertionError("subdivision without parent country was accepted")

def test_subdivision_code_country_prefix_is_enforced():
    from worldcore.jurisdictions import JurisdictionProfile
    try:
        JurisdictionRegistry._validate(JurisdictionProfile(
            country_code="US",jurisdiction_code="CA-ON",version=1,display_name="Wrong prefix"))
    except ValueError:
        pass
    else:
        raise AssertionError("mismatched subdivision prefix was accepted")
