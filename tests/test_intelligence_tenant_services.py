import pytest
from worldcore.intelligence import IntelligenceStore
from worldcore.intelligence_io import IntelligenceIO
from worldcore.app import _build_market_intelligence_brief, _build_opportunity_evidence_bundles

def test_tenant_discovery_matching_and_legacy_listing_are_scoped(tmp_path):
    store=IntelligenceStore(tmp_path/"intel.sqlite")
    a=store.create_tenant_record(tenant_id="org-a",kind="company",name="Alpha",attributes={"tags":["robotics"]})
    store.create_tenant_record(tenant_id="org-a",kind="supplier",name="Robot Parts",attributes={"tags":["robotics"]})
    b=store.create_tenant_record(tenant_id="org-b",kind="company",name="Beta",attributes={"tags":["robotics"]})
    assert len(store.discover_tenant("org-a","Alpha"))==1
    assert len(store.match_tenant("org-a",a["record_id"]))==1
    with pytest.raises(KeyError):
        store.match_tenant("org-b",a["record_id"])
    assert all(r["tenant_id"] is None for r in store.list_records())

def test_agents_approvals_and_events_are_isolated(tmp_path):
    store=IntelligenceStore(tmp_path/"intel.sqlite")
    a=store.register_tenant_agent("org-a",agent_id="research",name="Research A",purpose="",capabilities=["search"])
    b=store.register_tenant_agent("org-b",agent_id="research",name="Research B",purpose="",capabilities=["search"])
    assert a["name"]=="Research A" and b["name"]=="Research B"
    assert store.list_tenant_agents("org-a")[0]["name"]=="Research A"
    approval=store.request_tenant_approval("org-a","publish",{},"user-a")
    assert store.get_tenant_approval("org-b",approval["approval_id"]) is None
    store.record_tenant_event("org-a","created","record-a",{})
    store.record_tenant_event("org-b","created","record-b",{})
    assert [e["subject"] for e in store.list_tenant_events("org-a")]==["record-a"]
    assert [e["subject"] for e in store.list_tenant_events("org-b")]==["record-b"]
    assert store.list_events()==[]

def test_csv_import_sources_and_exports_are_tenant_scoped(tmp_path):
    path=tmp_path/"intel.sqlite"
    store=IntelligenceStore(path)
    io=IntelligenceIO(path)
    csv_text="kind,name,description,tags\ncompany,Same Name,Description,shared"
    a=io.import_csv(store,source_id="registry",csv_text=csv_text,consent_confirmed=True,tenant_id="org-a")
    b=io.import_csv(store,source_id="registry",csv_text=csv_text,consent_confirmed=True,tenant_id="org-b")
    assert a["imported_count"]==1 and b["imported_count"]==1
    assert len(store.list_tenant_records("org-a"))==1
    assert len(store.list_tenant_records("org-b"))==1
    assert len(io.list_sources("org-a"))==1 and len(io.list_sources("org-b"))==1
    assert len(io.list_imports(100,"org-a"))==1
    assert io.list_sources()==[] and io.list_imports()==[]
    assert "Same Name" in io.export_csv(store.list_tenant_records("org-a"))
    assert "Same Name" not in io.export_csv(store.list_tenant_records("org-c"))

def test_legacy_link_and_event_methods_remain_compatible_after_tenant_migration(tmp_path):
    store=IntelligenceStore(tmp_path/"intel.sqlite")
    legacy_a=store.create_record(kind="company",name="Legacy A")
    legacy_b=store.create_record(kind="supplier",name="Legacy B")
    store.link_records(legacy_a["record_id"],legacy_b["record_id"],"buys_from")
    store.record_event("legacy","legacy-subject",{})
    assert len(store.list_links())==1
    assert len(store.list_events())==1


def test_ranked_discovery_prefers_name_and_explains_matches(tmp_path):
    store = IntelligenceStore(tmp_path / "ranked.sqlite")
    weak = store.create_record(
        kind="supplier", name="Parts North",
        description="Supplier of solar equipment", attributes={"tags": ["energy"]},
    )
    strong = store.create_record(
        kind="company", name="Solar Energy North",
        description="Renewable systems", attributes={"tags": ["solar", "energy"]},
    )
    ranked = store.discover_ranked("solar energy")
    assert ranked[0]["record"]["record_id"] == strong["record_id"]
    assert ranked[0]["score"] > ranked[1]["score"]
    assert ranked[0]["matched_terms"] == ["solar", "energy"]
    assert "name" in ranked[0]["matched_fields"]
    assert {item["record"]["record_id"] for item in ranked} == {
        strong["record_id"], weak["record_id"]
    }


def test_ranked_discovery_requires_all_terms_and_is_deterministic(tmp_path):
    store = IntelligenceStore(tmp_path / "terms.sqlite")
    store.create_record(kind="company", name="Solar Works", attributes={"tags": ["energy"]})
    store.create_record(kind="supplier", name="Solar Parts", attributes={"tags": ["panels"]})
    first = store.discover_ranked("solar panels")
    second = store.discover_ranked("solar panels")
    assert [item["record"]["record_id"] for item in first] == [
        item["record"]["record_id"] for item in second
    ]
    assert len(first) == 1
    assert first[0]["record"]["name"] == "Solar Parts"


def test_ranked_discovery_validation_and_tenant_boundaries(tmp_path):
    store = IntelligenceStore(tmp_path / "tenant-ranked.sqlite")
    own = store.create_tenant_record(
        tenant_id="org-a", kind="company", name="Solar North",
        attributes={"tags": ["energy"]},
    )
    store.create_tenant_record(
        tenant_id="org-b", kind="company", name="Solar North",
        attributes={"tags": ["energy"]},
    )
    assert [item["record"]["record_id"] for item in
            store.discover_tenant_ranked("org-a", "solar energy")] == [own["record_id"]]
    assert store.discover_tenant("org-a", "solar energy")[0]["record_id"] == own["record_id"]
    assert store.discover_tenant("org-a", "solar energy")[0]["tenant_id"] == "org-a"
    with pytest.raises(ValueError):
        store.discover_ranked("!!!")
    with pytest.raises(ValueError):
        store.discover_tenant_ranked("", "solar")
    with pytest.raises(ValueError):
        store.discover_ranked("solar", limit=0)


def test_matching_uses_weighted_features_and_explains_results(tmp_path):
    store = IntelligenceStore(tmp_path / "matching.sqlite")
    source = store.create_record(
        kind="company", name="Solar buyer",
        description="Looking for clean power systems",
        attributes={"tags": ["solar", "storage"], "industry": ["energy"],
                    "regions": ["europe"], "categories": ["renewables"]},
    )
    strong = store.create_record(
        kind="supplier", name="European Solar Storage",
        description="Renewable power equipment",
        attributes={"tags": ["solar", "storage"], "industry": ["energy"],
                    "regions": ["europe"], "categories": ["renewables"]},
    )
    weak = store.create_record(
        kind="company", name="Unrelated company",
        attributes={"tags": ["office"], "industry": ["retail"]},
    )
    results = store.match(source["record_id"])
    assert results[0]["record"]["record_id"] == strong["record_id"]
    assert results[0]["score"] > 0.5
    assert {"tags", "industry", "region", "categories"} <= set(results[0]["matched_fields"])
    assert "solar" in results[0]["matched_terms"]
    assert all(item["record"]["record_id"] != weak["record_id"] for item in results)


def test_matching_validates_limit_and_supports_tenant_scoped_features(tmp_path):
    store = IntelligenceStore(tmp_path / "matching-tenant.sqlite")
    source = store.create_tenant_record(
        tenant_id="org-a", kind="company", name="Buyer",
        attributes={"tags": ["robotics"], "capabilities": ["assembly"]},
    )
    match = store.create_tenant_record(
        tenant_id="org-a", kind="supplier", name="Robotics supplier",
        attributes={"tags": ["robotics"], "capabilities": ["assembly"]},
    )
    store.create_tenant_record(
        tenant_id="org-b", kind="supplier", name="Other tenant supplier",
        attributes={"tags": ["robotics"], "capabilities": ["assembly"]},
    )
    results = store.match_tenant("org-a", source["record_id"])
    assert [item["record"]["record_id"] for item in results] == [match["record_id"]]
    assert results[0]["record"]["tenant_id"] == "org-a"
    with pytest.raises(ValueError):
        store.match_tenant("org-a", source["record_id"], limit=0)
    with pytest.raises(ValueError):
        store.match_tenant("", source["record_id"])


def test_graph_analysis_returns_direct_and_explained_second_degree_links(tmp_path):
    store = IntelligenceStore(tmp_path / "graph-analysis.sqlite")
    a = store.create_record(kind="company", name="A")
    b = store.create_record(kind="supplier", name="B")
    c = store.create_record(kind="product", name="C")
    d = store.create_record(kind="investor", name="D")
    store.link_records(a["record_id"], b["record_id"], "buys_from")
    store.link_records(b["record_id"], c["record_id"], "supplies")
    store.link_records(b["record_id"], d["record_id"], "funded_by")
    result = store.analyze_graph(a["record_id"])
    assert result["degree"] == 1
    assert result["relation_counts"] == {"buys_from": 1}
    assert result["neighbors"][0]["record"]["record_id"] == b["record_id"]
    assert {item["record"]["record_id"] for item in result["second_degree_candidates"]} == {
        c["record_id"], d["record_id"]
    }
    assert "not asserted" in result["explanation"]


def test_tenant_graph_analysis_cannot_cross_organization_boundary(tmp_path):
    store = IntelligenceStore(tmp_path / "tenant-graph.sqlite")
    a = store.create_tenant_record(tenant_id="org-a", kind="company", name="A")
    b = store.create_tenant_record(tenant_id="org-a", kind="supplier", name="B")
    other = store.create_tenant_record(tenant_id="org-b", kind="supplier", name="Other")
    store.link_tenant_records("org-a", a["record_id"], b["record_id"], "buys_from")
    result = store.analyze_tenant_graph("org-a", a["record_id"])
    assert [item["record"]["record_id"] for item in result["neighbors"]] == [b["record_id"]]
    with pytest.raises(KeyError):
        store.analyze_tenant_graph("org-a", other["record_id"])
    with pytest.raises(ValueError):
        store.analyze_tenant_graph("", a["record_id"])


def test_opportunity_scoring_is_explainable_and_risk_sensitive(tmp_path):
    store = IntelligenceStore(tmp_path / "opportunities.sqlite")
    high = store.create_record(
        kind="opportunity", name="High potential",
        attributes={"potential": 90, "value": 80, "urgency": 70, "risk": 10},
    )
    low = store.create_record(
        kind="opportunity", name="High risk",
        attributes={"potential": 90, "value": 80, "urgency": 70, "risk": 90},
    )
    results = store.score_opportunities()
    assert results[0]["record"]["record_id"] == high["record_id"]
    assert results[0]["score"] > results[1]["score"]
    assert results[0]["confidence"] == 100
    assert results[0]["missing_signals"] == []
    assert results[0]["score_version"] == "opportunity-v1"
    assert "not a financial forecast" in results[0]["explanation"]


def test_opportunity_scoring_exposes_missing_evidence_and_validates_limit(tmp_path):
    store = IntelligenceStore(tmp_path / "opportunity-evidence.sqlite")
    store.create_record(
        kind="opportunity", name="Partial data",
        attributes={"potential": 75, "value": "unknown", "risk": 20},
    )
    result = store.score_opportunities()[0]
    assert result["score"] is not None
    assert result["confidence"] == 50
    assert result["missing_signals"] == ["value", "urgency"]
    with pytest.raises(ValueError):
        store.score_opportunities(limit=0)


def test_tenant_opportunity_scoring_is_isolated(tmp_path):
    store = IntelligenceStore(tmp_path / "tenant-opportunities.sqlite")
    own = store.create_tenant_record(
        tenant_id="org-a", kind="opportunity", name="Own opportunity",
        attributes={"potential": 80, "value": 80, "urgency": 60, "risk": 10},
    )
    store.create_tenant_record(
        tenant_id="org-b", kind="opportunity", name="Other tenant opportunity",
        attributes={"potential": 100, "value": 100, "urgency": 100, "risk": 0},
    )
    results = store.score_tenant_opportunities("org-a")
    assert len(results) == 1
    assert results[0]["record"]["record_id"] == own["record_id"]
    assert results[0]["record"]["tenant_id"] == "org-a"
    with pytest.raises(ValueError):
        store.score_tenant_opportunities("")


def test_opportunity_network_separates_direct_parties_and_indirect_candidates(tmp_path):
    store = IntelligenceStore(tmp_path / "opportunity-network.sqlite")
    opportunity = store.create_record(
        kind="opportunity", name="Solar procurement",
        attributes={"potential": 80, "value": 70, "urgency": 60, "risk": 20},
    )
    company = store.create_record(kind="company", name="Solar buyer")
    supplier = store.create_record(kind="supplier", name="Panel supplier")
    investor = store.create_record(kind="investor", name="Energy fund")
    store.link_records(opportunity["record_id"], company["record_id"], "issued_by")
    store.link_records(company["record_id"], supplier["record_id"], "buys_from")
    store.link_records(company["record_id"], investor["record_id"], "funded_by")
    result = store.analyze_opportunity_network(opportunity["record_id"])
    assert result["direct_party_count"] == 1
    assert result["direct_parties"][0]["record"]["record_id"] == company["record_id"]
    assert result["direct_parties"][0]["relationship"] == "issued_by"
    indirect_ids = {item["record"]["record_id"] for item in result["indirect_candidates"]}
    assert supplier["record_id"] in indirect_ids
    assert investor["record_id"] in indirect_ids
    assert all(not item["direct"] for item in result["indirect_candidates"])
    assert result["opportunity_score"]["score"] is not None
    assert "not confirmed counterparties" in result["explanation"]


def test_tenant_opportunity_network_isolated_and_validates_kind(tmp_path):
    store = IntelligenceStore(tmp_path / "tenant-opportunity-network.sqlite")
    opportunity = store.create_tenant_record(
        tenant_id="org-a", kind="opportunity", name="Local tender",
    )
    company = store.create_tenant_record(
        tenant_id="org-a", kind="company", name="Local buyer",
    )
    other = store.create_tenant_record(
        tenant_id="org-b", kind="supplier", name="Other supplier",
    )
    store.link_tenant_records("org-a", opportunity["record_id"], company["record_id"], "issued_by")
    result = store.analyze_tenant_opportunity_network("org-a", opportunity["record_id"])
    assert [item["record"]["record_id"] for item in result["direct_parties"]] == [company["record_id"]]
    with pytest.raises(KeyError):
        store.analyze_tenant_opportunity_network("org-a", other["record_id"])
    non_opportunity = store.create_tenant_record(
        tenant_id="org-a", kind="company", name="Not an opportunity",
    )
    with pytest.raises(ValueError):
        store.analyze_tenant_opportunity_network("org-a", non_opportunity["record_id"])
    with pytest.raises(ValueError):
        store.analyze_tenant_opportunity_network("", opportunity["record_id"])


def test_opportunity_party_recommendations_rank_evidence_and_mark_existing_links(tmp_path):
    store = IntelligenceStore(tmp_path / "opportunity-recommendations.sqlite")
    opportunity = store.create_record(
        kind="opportunity", name="Industrial robotics tender",
        description="Automation and robotic assembly procurement",
        attributes={"tags": ["robotics", "automation"], "industry": ["manufacturing"],
                    "regions": ["europe"], "capabilities": ["assembly"]},
    )
    supplier = store.create_record(
        kind="supplier", name="Robotics integrator",
        attributes={"tags": ["robotics", "automation"], "industry": ["manufacturing"],
                    "regions": ["europe"], "capabilities": ["assembly"]},
    )
    investor = store.create_record(
        kind="investor", name="Unrelated fund",
        attributes={"tags": ["agriculture"], "industry": ["food"]},
    )
    company = store.create_record(
        kind="company", name="Automation buyer",
        attributes={"tags": ["automation"], "industry": ["manufacturing"]},
    )
    store.link_records(opportunity["record_id"], company["record_id"], "issued_by")
    result = store.recommend_opportunity_parties(opportunity["record_id"])
    ids = [item["record"]["record_id"] for item in result["recommendations"]]
    assert supplier["record_id"] in ids
    assert company["record_id"] in ids
    assert investor["record_id"] not in ids
    company_result = next(item for item in result["recommendations"]
                          if item["record"]["record_id"] == company["record_id"])
    assert company_result["relationship_status"] == "already_linked"
    assert company_result["existing_relations"] == ["issued_by"]
    assert company_result["match_score"] > 0
    assert company_result["matched_terms"]


def test_tenant_opportunity_party_recommendations_are_isolated(tmp_path):
    store = IntelligenceStore(tmp_path / "tenant-opportunity-recommendations.sqlite")
    opportunity = store.create_tenant_record(
        tenant_id="org-a", kind="opportunity", name="Medical robotics",
        attributes={"tags": ["robotics", "medical"], "industry": ["healthcare"]},
    )
    own = store.create_tenant_record(
        tenant_id="org-a", kind="supplier", name="Local robotics supplier",
        attributes={"tags": ["robotics", "medical"], "industry": ["healthcare"]},
    )
    store.create_tenant_record(
        tenant_id="org-b", kind="supplier", name="Other tenant supplier",
        attributes={"tags": ["robotics", "medical"], "industry": ["healthcare"]},
    )
    result = store.recommend_tenant_opportunity_parties("org-a", opportunity["record_id"])
    assert [item["record"]["record_id"] for item in result["recommendations"]] == [own["record_id"]]
    with pytest.raises(KeyError):
        store.recommend_tenant_opportunity_parties("org-a", "not-a-record")
    company = store.create_tenant_record(tenant_id="org-a", kind="company", name="Not an opportunity")
    with pytest.raises(ValueError):
        store.recommend_tenant_opportunity_parties("org-a", company["record_id"])
    with pytest.raises(ValueError):
        store.recommend_tenant_opportunity_parties("org-a", opportunity["record_id"], limit=0)


def test_opportunity_party_recommendations_include_all_graph_party_types(tmp_path):
    store = IntelligenceStore(tmp_path / "opportunity-all-party-types.sqlite")
    opportunity = store.create_record(
        kind="opportunity", name="European robotics procurement",
        attributes={"tags": ["robotics", "automation"], "industry": ["manufacturing"]},
    )
    candidates = [
        store.create_record(
            kind=kind, name=f"{kind.title()} robotics partner",
            attributes={"tags": ["robotics", "automation"], "industry": ["manufacturing"]},
        )
        for kind in ("company", "supplier", "investor", "customer", "person",
                     "product", "tender", "patent")
    ]
    result = store.recommend_opportunity_parties(opportunity["record_id"])
    recommended = {item["record"]["record_id"] for item in result["recommendations"]}
    assert recommended == {item["record_id"] for item in candidates}
    assert set(result["eligible_kinds"]) == {
        "company", "supplier", "investor", "customer", "person",
        "product", "tender", "patent",
    }
    assert all(item["match_score"] > 0 for item in result["recommendations"])



def test_opportunity_evidence_bundles_respect_tenant_data_boundaries(tmp_path):
    store = IntelligenceStore(tmp_path / "tenant-opportunity-evidence.sqlite")
    own_opportunity = store.create_tenant_record(
        tenant_id="org-a", kind="opportunity", name="Regional robotics tender",
        description="Robotics automation procurement",
        attributes={"tags": ["robotics", "automation"]},
    )
    store.create_tenant_record(
        tenant_id="org-b", kind="opportunity", name="Regional robotics tender",
        description="Robotics automation procurement",
        attributes={"tags": ["robotics", "automation"]},
    )
    own_event = store.record_tenant_event(
        "org-a", "market.signal", "Regional robotics tender",
        {
            "signal_type": "tender_opportunity",
            "source_name": "Org A procurement feed",
            "source_reference": "https://a.example.test/tender/1",
            "source_host": "a.example.test",
            "entities": ["robotics automation"],
            "verification_status": "unverified",
        },
    )
    store.record_tenant_event(
        "org-b", "market.signal", "Regional robotics tender",
        {
            "signal_type": "tender_opportunity",
            "source_name": "Org B private feed",
            "source_reference": "https://b.example.test/tender/2",
            "source_host": "b.example.test",
            "entities": ["robotics automation"],
            "verification_status": "unverified",
        },
    )

    tenant_events = store.list_tenant_events("org-a")
    tenant_records = store.list_tenant_records("org-a")
    brief = _build_market_intelligence_brief(tenant_events, records=tenant_records)
    bundles = _build_opportunity_evidence_bundles(tenant_events, tenant_records, brief)

    assert bundles["opportunity_count"] == 1
    assert bundles["opportunities_with_signals"] == 1
    bundle = bundles["bundles"][0]
    assert bundle["opportunity"]["record_id"] == own_opportunity["record_id"]
    assert [item["event_id"] for item in bundle["signals"]] == [own_event["event_id"]]
    assert bundle["signals"][0]["source_provenance"]["evidence"]["source_host"] == "a.example.test"
    assert bundle["signals"][0]["verification_status"] == "unverified"
    assert "b.example.test" not in str(bundles)
    assert store.get_tenant_event("org-a", own_event["event_id"]) is not None
    assert store.get_tenant_event("org-b", own_event["event_id"]) is None
