from worldcore.jurisdictions import JurisdictionProfile, JurisdictionRegistry

def p(**kw):
    d=dict(country_code="cz",jurisdiction_code="country",version=1,display_name="Czechia",
           locales=("cs-CZ",),currencies=("czk",))
    d.update(kw)
    return JurisdictionProfile(**d)

def test_register_lookup_and_normalization(tmp_path):
    r=JurisdictionRegistry(tmp_path/"j.db"); x=r.register(p())
    assert x["country_code"]=="CZ" and x["currencies"]==["CZK"]
    assert r.get("CZ")["profile_id"]==x["profile_id"]

def test_versions_are_immutable_and_latest_is_selected(tmp_path):
    r=JurisdictionRegistry(tmp_path/"j.db"); r.register(p())
    r.register(p(version=2,display_name="Czechia v2",status="reviewed"))
    assert r.get("CZ")["version"]==2 and r.get("CZ",version=1)["display_name"]=="Czechia"

def test_non_increasing_version_rejected(tmp_path):
    r=JurisdictionRegistry(tmp_path/"j.db"); r.register(p())
    for n in (1,0):
        try: r.register(p(version=n))
        except ValueError: pass
        else: raise AssertionError("invalid version accepted")

def test_country_and_subnational_profiles_are_distinct(tmp_path):
    r=JurisdictionRegistry(tmp_path/"j.db"); r.register(p())
    r.register(p(country_code="US",jurisdiction_code="US-CA",display_name="California"))
    assert r.get("US","US-CA")["display_name"]=="California"

def test_invalid_fields_rejected(tmp_path):
    r=JurisdictionRegistry(tmp_path/"j.db")
    for x in (p(country_code="CZE"),p(locales=("bad locale",)),p(currencies=("EURO",)),
              p(payment_status="approved"),p(effective_from="not-a-date"),
              p(effective_from="2026-02-01T00:00:00Z",effective_until="2026-01-01T00:00:00Z")):
        try: r.register(x)
        except ValueError: pass
        else: raise AssertionError("invalid profile accepted")

def test_unknown_capabilities_are_not_assumed_available(tmp_path):
    x=JurisdictionRegistry(tmp_path/"j.db").register(p())
    assert x["payment_status"]=="unknown" and x["sales_status"]=="unknown"
    assert x["tax_status"]=="not_configured"

def test_retired_latest_profile_hidden_by_default(tmp_path):
    r=JurisdictionRegistry(tmp_path/"j.db"); r.register(p())
    r.register(p(version=2,status="retired"))
    assert r.list_profiles()==[] and len(r.list_profiles(include_retired=True))==1

def test_empty_registry_does_not_claim_global_coverage(tmp_path):
    s=JurisdictionRegistry(tmp_path/"j.db").registry_status()
    assert s["profile_count"]==0 and not s["global_coverage_complete"]
    assert not s["legal_compliance_certified"]
