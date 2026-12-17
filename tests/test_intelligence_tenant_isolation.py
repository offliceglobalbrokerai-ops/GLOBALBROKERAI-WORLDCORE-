import pytest
from worldcore.intelligence import IntelligenceStore

def test_intelligence_records_are_isolated_by_tenant(tmp_path):
    store=IntelligenceStore(tmp_path/"intel.sqlite")
    legacy=store.create_record(kind="company",name="Legacy")
    a=store.create_tenant_record(tenant_id="org-a",kind="company",name="Alpha")
    b=store.create_tenant_record(tenant_id="org-b",kind="company",name="Beta")
    assert [r["name"] for r in store.list_tenant_records("org-a")]==["Alpha"]
    assert store.get_tenant_record("org-a",b["record_id"]) is None
    assert store.get_tenant_record("org-a",legacy["record_id"]) is None
    assert store.list_tenant_records("org-b")[0]["name"]=="Beta"

def test_intelligence_links_cannot_cross_tenant_boundary(tmp_path):
    store=IntelligenceStore(tmp_path/"intel.sqlite")
    a=store.create_tenant_record(tenant_id="org-a",kind="company",name="A")
    b=store.create_tenant_record(tenant_id="org-b",kind="supplier",name="B")
    with pytest.raises(KeyError):
        store.link_tenant_records("org-a",a["record_id"],b["record_id"],"buys_from")
    own=store.create_tenant_record(tenant_id="org-a",kind="supplier",name="A supplier")
    store.link_tenant_records("org-a",a["record_id"],own["record_id"],"buys_from")
    assert len(store.list_tenant_links("org-a"))==1
    assert store.list_tenant_links("org-b")==[]
