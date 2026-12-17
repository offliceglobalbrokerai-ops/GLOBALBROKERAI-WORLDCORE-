import pytest
from worldcore.intelligence import IntelligenceStore
from worldcore.intelligence_io import IntelligenceIO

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
