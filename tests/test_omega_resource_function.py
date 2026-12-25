"""Tests for OMEGA Resource & Infrastructure Center (function 008)."""
import pytest
from worldcore.kernel import Kernel
from worldcore.omega import OmegaControlPlane
from worldcore.omega_resource_function_registry import OMEGA_RESOURCE_CENTER_ID, OmegaResourceFunctionRegistry

def test_registry_has_100_stable_ordered_subfunctions():
    r=OmegaResourceFunctionRegistry(); items=r.list_subfunctions()
    assert r.validate()["valid"] is True and len(items)==100
    assert [x["sequence"] for x in items]==list(range(1,101))
    assert len({x["function_id"] for x in items})==100
    assert items[0]["function_id"]==f"{OMEGA_RESOURCE_CENTER_ID}.001"
    assert items[-1]["function_id"]==f"{OMEGA_RESOURCE_CENTER_ID}.100"
    assert all(x["parent_function_id"]==OMEGA_RESOURCE_CENTER_ID for x in items)

def test_registry_depends_on_previous_seven_functions():
    assert len(OmegaResourceFunctionRegistry.parent["depends_on"])==7
    assert "omega.autonomous_agent_workforce_center" in OmegaResourceFunctionRegistry.parent["depends_on"]

def test_resource_center_is_registered_and_evidenced(tmp_path):
    o=OmegaControlPlane(Kernel(tmp_path/"resource-catalog.sqlite3")); c=o.list_resource_functions()
    assert c["validation"]["valid"] is True and c["capabilities"]["total"]==100
    assert c["capabilities"]["implemented"]==100 and c["capabilities"]["resource_allocation_enabled"] is False
    report=o.validate_all_function_links()
    assert report["main_function_count"]==10 and report["total_subfunction_count"]==1000
    assert len(o.evidence_function_runtime.list_evidence(limit=1000))==1000

@pytest.mark.parametrize("sequence",[1,10,11,20,21,30,31,40,41,50,51,60,61,70,71,80,81,90,91,100])
def test_subfunctions_execute_read_only_handlers(tmp_path,sequence):
    o=OmegaControlPlane(Kernel(tmp_path/f"resource-{sequence}.sqlite3")); fid=f"{OMEGA_RESOURCE_CENTER_ID}.{sequence:03d}"
    r=o.execute_resource_subfunction(fid)
    assert r["status"]=="completed" and r["executed"] is True and r["function_id"]==fid
    assert r["execution_authorized"] is False and r["mutation_applied"] is False
    assert r["result"]["resource_allocation_performed"] is False
    assert r["result"]["infrastructure_changed"] is False and r["result"]["backup_performed"] is False

def test_snapshot_measures_local_host_and_kernel(tmp_path):
    o=OmegaControlPlane(Kernel(tmp_path/"resource-snapshot.sqlite3"))
    s=o.execute_resource_subfunction(f"{OMEGA_RESOURCE_CENTER_ID}.001")["result"]["resource_snapshot"]
    assert s["cpu"]["logical_cpu_count"]>=1 and s["storage"]["total_bytes"]>0
    assert "measurement_available" in s["memory"] and s["kernel"]["module_count"]>=1
    assert s["remote_infrastructure_measured"] is False

def test_execution_records_evidence_and_event(tmp_path):
    k=Kernel(tmp_path/"resource-evidence.sqlite3"); o=OmegaControlPlane(k); fid=f"{OMEGA_RESOURCE_CENTER_ID}.001"
    assert o.execute_resource_subfunction(fid,{"actor":"test-suite"})["status"]=="completed"
    a=o.evidence_function_runtime.list_activity(fid)
    assert a[0]["operation"]=="resource_subfunction.request" and a[0]["outcome"]=="completed"
    assert any(x["name"]=="omega.resource.subfunction.executed" for x in k.list_events())

@pytest.mark.parametrize(("fid","payload","error","message"),[
    (None,{},TypeError,"function_id must be text"),("omega.unknown.001",{},KeyError,"Unknown OMEGA Resource"),
    (f"{OMEGA_RESOURCE_CENTER_ID}.001",[],ValueError,"payload must be an object"),
    (f"{OMEGA_RESOURCE_CENTER_ID}.001",{"limit":True},ValueError,"limit must be an integer"),
    (f"{OMEGA_RESOURCE_CENTER_ID}.001",{"limit":501},ValueError,"limit must be an integer"),
    (f"{OMEGA_RESOURCE_CENTER_ID}.001",{f"field_{i}":i for i in range(33)},ValueError,"at most 32 fields")])
def test_invalid_requests_are_rejected(tmp_path,fid,payload,error,message):
    o=OmegaControlPlane(Kernel(tmp_path/"resource-invalid.sqlite3"))
    with pytest.raises(error,match=message): o.execute_resource_subfunction(fid,payload)

def test_registry_returns_defensive_copies():
    r=OmegaResourceFunctionRegistry(); items=r.list_subfunctions(); items[0]["name"]="tampered"
    assert r.get_subfunction(f"{OMEGA_RESOURCE_CENTER_ID}.001")["name"]!="tampered"

def test_runtime_does_not_change_module_states(tmp_path):
    o=OmegaControlPlane(Kernel(tmp_path/"resource-read-only.sqlite3"))
    before=[(m.module_id,m.state.value) for m in o.kernel.list_modules()]
    result=o.execute_resource_subfunction(f"{OMEGA_RESOURCE_CENTER_ID}.100")
    assert [(m.module_id,m.state.value) for m in o.kernel.list_modules()]==before
    assert result["mutation_applied"] is False


def test_all_100_resource_subfunctions_have_native_read_only_handlers(tmp_path):
    omega=OmegaControlPlane(Kernel(tmp_path/"resource-all-handlers.sqlite3"))
    items=omega.resource_function_registry.list_subfunctions()
    assert len(items)==100
    for item in items:
        result=omega.execute_resource_subfunction(item["function_id"])
        assert result["status"]=="completed"
        assert result["executed"] is True
        assert result["function_id"]==item["function_id"]
        assert result["mutation_applied"] is False
        assert result["execution_authorized"] is False
